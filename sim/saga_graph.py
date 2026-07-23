"""SPEC_SAGA_HARNESS — role-agent saga via a light LangGraph, grounded in real sim state.

Decomposes the monolithic saga (saga_cast.narrate / story_log._build_prompt) into role POINT-TASKS on a WEAK
Ollama model — the Maw (the queen's will), the Manager (the war-council), the Herald (the swarm's pheromone
consensus) — that ROLL UP on a STRONG model (the chronicler), through a small langgraph StateGraph. Each role
is grounded in ACTUAL sim signals (maw_directive, pheromone-channel consensus, diplomacy) so the saga has real
crunch and never invents events.

ADVANCED-tier + FAIL-SOFT (SH1): langgraph pulls pydantic-core (Rust) -> requirements-advanced.txt. `build_saga`
returns None on ANY failure (langgraph absent, Ollama down, a node error); callers fall back to the single-call
saga. With this module / langgraph absent, the game is byte-identical. Nodes hit Ollama via a local urllib call
(no langchain-ollama binding) -> the only new dep is langgraph itself. "Very light."

Nodes run SEQUENTIALLY: Ollama serializes on one GPU, so parallel fan-out buys no wall-clock and only adds
merge-reducer complexity; sequential also bounds model-reload thrash (the point model stays loaded across the
three role nodes, then the 4b loads once for the roll-up).

Purity: all sim reads are pure (float reads + numpy sums); consumes NO RNG, mutates nothing. A benign race with
the stepper thread is tolerable (narration only).
"""
import json
import urllib.request
from typing import Any, Dict, List, Optional, TypedDict

POINT_MODEL = "qwen3.5-oc:0.8b"      # weak/fast model for the role point-tasks
ROLLUP_MODEL = "qwen3.5-oc:4b"       # strong model for the chronicler roll-up (matches the current saga model)
DEFAULT_HOST = "127.0.0.1:11434"
_STOP_SIGNS = ("<think>", "</think>")
_DIR_NAMES = ("aggression", "mobility", "verticality", "forage")   # maw_directive d0-d3 (d4+ = affordances)
_PHER = ("forage", "danger", "territory", "rally")                 # PheromoneType FOOD_TRAIL/DANGER/TERRITORY/RALLY


def _ollama(host: str, model: str, prompt: str, timeout: float = 60.0) -> str:
    """One fail-soft Ollama /api/generate call (non-thinking). Returns text, or '' on any error."""
    body = json.dumps({"model": model, "prompt": prompt, "stream": False, "think": False,
                       "options": {"temperature": 0.8}}).encode()
    base = host if str(host).startswith("http") else f"http://{host}"   # accept bare host OR full URL
    req = urllib.request.Request(f"{base.rstrip('/')}/api/generate", body, {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            txt = json.loads(r.read())["response"]
    except Exception:
        return ""
    for s in _STOP_SIGNS:                       # strip any <think> block from reasoning models
        if s in txt:
            txt = txt.split(s)[-1] if s == "</think>" else txt.split(s)[0]
    return txt.strip()


# ---- grounding (pure reads; no RNG, no mutation) ----

def _maw_will(col, row: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """The Maw's will from the real RL directive: dominant of d0-d3 (aggression/mobility/verticality/forage) +
    a threshold-free food-security ratio food/(food+units) (the sandkings.py:2768 idiom, no authored cut)."""
    d = getattr(col, "maw_directive", None)
    if d is None:
        return None
    try:
        vec = [float(x) for x in (d.tolist() if hasattr(d, "tolist") else list(d))][:4]
    except Exception:
        return None
    if not vec:
        return None
    top = max(range(len(vec)), key=lambda i: vec[i])
    food = float(row.get("food", 0.0)); units = max(1, int(row.get("units", 1)))
    return {"drive": _DIR_NAMES[top], "vec": {n: round(v, 2) for n, v in zip(_DIR_NAMES, vec)},
            "food": round(food, 0), "need": round(food / (food + units), 2)}


def _herald_mood(sim, cid: int) -> Optional[Dict[str, Any]]:
    """The swarm's pheromone consensus: sum each channel's trail for this colony; the DOMINANT channel is the
    mood (forage/danger/territory/rally), with its share. Derived argmax — no authored threshold."""
    tr = getattr(getattr(sim, "pheromones", None), "trails", None)
    if tr is None:
        return None
    try:
        import numpy as np
        sums = tr[..., cid, :].sum(axis=(0, 1, 2))     # (channels,) totals over space for this colony
        tot = float(sums.sum())
        if tot <= 0:
            return None
        ch = int(np.argmax(sums))
        return {"mood": _PHER[ch] if ch < len(_PHER) else f"ch{ch}", "share": round(float(sums[ch]) / tot, 2)}
    except Exception:
        return None


def _house_of(cur: Dict[str, Any], cid: Optional[int]) -> str:
    for c in cur.get("colonies", []):
        if c.get("id") == cid:
            return c.get("house") or f"colony {cid}"
    return "a rival"


def _gather(sim, cur: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Grounded per-house context from the snapshot (cur) + live sim signals (maw_directive, pheromones)."""
    colmap = {getattr(c, "colony_id", i): c for i, c in enumerate(getattr(sim, "colonies", []))}
    houses = []
    for row in cur.get("colonies", []):
        if not row.get("alive"):
            continue
        cid = row["id"]; col = colmap.get(cid)
        h = {"house": row.get("house") or f"House {cid}", "at_war": bool(row.get("at_war")),
             "war_target": row.get("war_target"), "techs": row.get("techs", []) or [],
             "territory": row.get("territory", 0), "wealth": row.get("wealth", 0),
             "units": row.get("units", 0), "food": row.get("food", 0)}
        if col is not None:
            h["will"] = _maw_will(col, row)
            h["mood"] = _herald_mood(sim, cid)
        houses.append(h)
    return houses


# ---- the graph state + nodes (sequential: maw -> manager -> herald -> chronicler) ----

class SagaState(TypedDict, total=False):
    host: str
    pmodel: str
    rmodel: str
    houses: List[Dict[str, Any]]
    cur: Dict[str, Any]
    events: List[str]
    board: str
    thoughts: str
    maw_text: str
    manager_text: str
    herald_text: str
    saga: str


def _maw_node(state: SagaState) -> Dict[str, Any]:
    lines = []
    for h in state["houses"]:
        w = h.get("will")
        if not w:
            continue
        p = (f"You are the MAW — the stationary queen of house {h['house']} in a sealed medieval insectoid "
             f"terrarium. In ONE grim first-person sentence, voice your WILL this age. Your instinct leans "
             f"'{w['drive']}' (drives {w['vec']}); granary {w['food']}, food-security {w['need']} (0=famine, "
             f"1=plenty). No preamble, no lists.")
        t = _ollama(state["host"], state["pmodel"], p, 45)
        if t:
            lines.append(f"{h['house']}: {t}")
    return {"maw_text": "\n".join(lines)}


def _manager_node(state: SagaState) -> Dict[str, Any]:
    lines = []
    for h in state["houses"]:
        if not h.get("at_war"):                        # only a house at war convenes a council
            continue
        tgt = _house_of(state["cur"], h.get("war_target"))
        techs = ", ".join(h["techs"][:4]) or "no craft"
        p = (f"You are the war-MANAGER (king's council) of house {h['house']}. ONE terse council line: the "
             f"strategy against {tgt}. You hold {h['territory']} territory cells, wealth {h['wealth']}, and "
             f"know {techs}. Ground it in tunnels/sand/catapults. No preamble.")
        t = _ollama(state["host"], state["pmodel"], p, 45)
        if t:
            lines.append(f"{h['house']} vs {tgt}: {t}")
    return {"manager_text": "\n".join(lines)}


def _herald_node(state: SagaState) -> Dict[str, Any]:
    lines = []
    for h in state["houses"]:
        m = h.get("mood")
        if not m:
            continue
        p = (f"You are the HERALD reading the pheromone haze over house {h['house']}. The swarm's dominant scent "
             f"is '{m['mood']}' ({int(m['share'] * 100)}% of the trail). ONE terse line on the collective mood of "
             f"the swarm. No preamble.")
        t = _ollama(state["host"], state["pmodel"], p, 45)
        if t:
            lines.append(f"{h['house']} swarm: {t}")
    return {"herald_text": "\n".join(lines)}


def _chronicler_node(state: SagaState) -> Dict[str, Any]:
    parts = []
    for label, key in (("THE MAWS' WILL", "maw_text"), ("THE WAR-COUNCILS", "manager_text"),
                       ("THE SWARM (pheromone haze)", "herald_text")):
        v = state.get(key)
        if v:
            parts.append(f"{label}:\n{v}")
    dispatches = "\n\n".join(parts) or "the roles are silent this age"
    prompt = (
        "You chronicle the AGES of a MEDIEVAL terrarium of sentient insectoid colonies — ant-hives with kings, "
        "priests, catapults, tunnels, granaries, water and weather and tech. They live out war and survival "
        "sealed in a tank (do not dwell on the glass). NO sci-fi, no sport words. Do NOT invent events beyond "
        "the data below.\n\n"
        "The terrarium's own voices have spoken this age — the maws' will, the war-councils, the swarm's mood "
        "read from the pheromone haze. WEAVE their dispatches, the happenings, and the standings into 3-5 grim, "
        "vivid sentences. Name the houses; ground it in the tank (sand, tunnels, the maw). No lists.\n\n"
        f"{state.get('board', '')}"
        f"THE VOICES:\n{dispatches}\n\n"
        f"HAPPENINGS THIS AGE: {'; '.join(state.get('events') or []) or 'an uneasy lull, no blood spilled'}.\n"
        f"BROODING THOUGHTS: {state.get('thoughts') or 'inscrutable'}.\n")
    return {"saga": _ollama(state["host"], state["rmodel"], prompt, 120)}


def _build_graph(StateGraph, START, END):
    g = StateGraph(SagaState)
    g.add_node("maw", _maw_node)
    g.add_node("manager", _manager_node)
    g.add_node("herald", _herald_node)
    g.add_node("chronicler", _chronicler_node)
    g.add_edge(START, "maw")
    g.add_edge("maw", "manager")
    g.add_edge("manager", "herald")
    g.add_edge("herald", "chronicler")
    g.add_edge("chronicler", END)
    return g.compile()


def build_saga(sim, prev: Dict[str, Any], cur: Dict[str, Any], events: List[str],
               standings: Optional[Dict[int, Dict[str, Any]]] = None, thoughts: str = "",
               host: str = DEFAULT_HOST, point_model: str = POINT_MODEL,
               rollup_model: str = ROLLUP_MODEL) -> Optional[str]:
    """Run the role-agent saga graph; return the saga text, or None on ANY failure (SH1 fail-soft) so the caller
    falls back to the single-call saga. Pure reads of sim; consumes no RNG."""
    try:
        from langgraph.graph import StateGraph, START, END
    except Exception:
        return None
    try:
        houses = _gather(sim, cur)
        if not houses:
            return None
        board = ""
        if standings:
            try:
                from standings import format_standings
                tbl = format_standings(cur.get("colonies", []), standings)
                if tbl:
                    board = "STANDINGS (^ rising / v falling / - steady):\n" + tbl + "\n"
            except Exception:
                board = ""
        app = _build_graph(StateGraph, START, END)
        out = app.invoke({"host": host, "pmodel": point_model, "rmodel": rollup_model,
                          "houses": houses, "cur": cur, "events": list(events or []),
                          "board": board, "thoughts": thoughts})
        saga = (out or {}).get("saga") or None
        return saga.strip() if saga else None
    except Exception:
        return None
