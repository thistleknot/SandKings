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


def _ollama(host: str, model: str, prompt: str, timeout: float = 60.0, temperature: float = 0.5) -> str:
    """One fail-soft Ollama /api/generate call (non-thinking). Returns text, or '' on any error.
    Low default temperature (0.5) keeps the prose plain — high temp is where the purple slop comes from."""
    body = json.dumps({"model": model, "prompt": prompt, "stream": False, "think": False,
                       "options": {"temperature": temperature}}).encode()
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
    sec = food / (food + units)                                   # threshold-free food security [0,1]
    word = "starving" if sec < 0.34 else ("lean" if sec < 0.6 else "fed")   # narration-only band (not a sim knob)
    return {"drive": _DIR_NAMES[top], "food_word": word}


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
        share = float(sums[ch]) / tot
        return {"mood": _PHER[ch] if ch < len(_PHER) else f"ch{ch}",
                "strong": share > 0.6}                            # qualitative, not a number to literalize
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
    prev_saga: str
    maw_text: str
    manager_text: str
    herald_text: str
    saga: str


_STYLE = ("Plain and hard, like a war dispatch — NOT fantasy prose. One sentence, under 16 words. "
          "No adjective stacking. Never mention glass, cages, being sealed/trapped, or 'the tank'. "
          "No numbers. No preamble.")


def _maw_node(state: SagaState) -> Dict[str, Any]:
    lines = []
    for h in state["houses"]:
        w = h.get("will")
        if not w:
            continue
        p = (f"You are the queen (maw) of house {h['house']}. Her people are {w['food_word']} and her instinct is "
             f"to {w['drive']}. State her intent this age in her own voice. {_STYLE}")
        t = _ollama(state["host"], state["pmodel"], p, 45, temperature=0.5)
        if t:
            lines.append(f"{h['house']}: {t}")
    return {"maw_text": "\n".join(lines)}


def _manager_node(state: SagaState) -> Dict[str, Any]:
    lines = []
    for h in state["houses"]:
        if not h.get("at_war"):                        # only a house at war convenes a council
            continue
        tgt = _house_of(state["cur"], h.get("war_target"))
        craft = (h["techs"][0] if h["techs"] else "spears")
        p = (f"You are the war-captain of house {h['house']}, marching on house {tgt}. Their edge is {craft}. "
             f"Give one battle order. {_STYLE}")
        t = _ollama(state["host"], state["pmodel"], p, 45, temperature=0.5)
        if t:
            lines.append(f"{h['house']} vs {tgt}: {t}")
    return {"manager_text": "\n".join(lines)}


def _herald_node(state: SagaState) -> Dict[str, Any]:
    _MOOD = {"forage": "hungry and scattered, hunting food", "danger": "alarmed, scenting a threat",
             "territory": "spreading, claiming ground", "rally": "massing for war"}
    lines = []
    for h in state["houses"]:
        m = h.get("mood")
        if not m:
            continue
        desc = _MOOD.get(m["mood"], m["mood"])
        p = (f"The swarm of house {h['house']} is {desc}. Report the mood of the workers in one line. {_STYLE}")
        t = _ollama(state["host"], state["pmodel"], p, 45, temperature=0.5)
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
    dispatches = "\n".join(parts) or "the houses are quiet this age"
    prev = (state.get("prev_saga") or "").strip()
    cont = (f"PREVIOUS AGE (continue the story FROM here — do not repeat it, carry it forward):\n{prev}\n\n"
            if prev else "")
    prompt = (
        "You are the terse chronicler of an ongoing war between insectoid ant-hive kingdoms (kings, catapults, "
        "tunnels, granaries). Write the NEXT age of the chronicle from the notes below.\n\n"
        "HARD RULES:\n"
        "- 3 to 4 sentences. Each under 20 words. Plain and grim, like a history, not a fantasy novel.\n"
        "- OPEN with the biggest change since last age — who ROSE or FELL in the standings (the ^/v marks).\n"
        "- Name only the 2-3 houses that MATTER this age (who rose, fell, warred, or starved). Use house NAMES "
        "exactly as written; never write 'Colony 1' or a number.\n"
        "- Ban these words: sealed, glass, tank, cage, trapped, suffocating, shadow, void. No adjective stacking, "
        "no numbers/percentages, no lists.\n"
        "- Only use facts in the notes. Do not invent. If it continues the previous age, make the thread clear.\n\n"
        f"{cont}"
        f"{state.get('board', '')}"
        f"WHAT HAPPENED: {'; '.join(state.get('events') or []) or 'an uneasy lull'}.\n"
        f"THE HOUSES' VOICES:\n{dispatches}\n")
    return {"saga": _ollama(state["host"], state["rmodel"], prompt, 120, temperature=0.5)}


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
               rollup_model: str = ROLLUP_MODEL, prev_saga: str = "") -> Optional[str]:
    """Run the role-agent saga graph; return the saga text, or None on ANY failure (SH1 fail-soft) so the caller
    falls back to the single-call saga. `prev_saga` (the last age's chronicle) threads continuity so ages read as
    one connected story. Pure reads of sim; consumes no RNG."""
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
                          "board": board, "thoughts": thoughts, "prev_saga": prev_saga or ""})
        saga = (out or {}).get("saga") or None
        return saga.strip() if saga else None
    except Exception:
        return None
