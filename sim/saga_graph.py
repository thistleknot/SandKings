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
        h = {"id": cid, "house": row.get("house") or f"House {cid}", "at_war": bool(row.get("at_war")),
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
    standings: Dict[int, Dict[str, Any]]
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
    # ONE batched call for all houses (fewer Ollama round-trips -> faster, esp. cold-start)
    hs = [h for h in state["houses"] if h.get("will")]
    if not hs:
        return {"maw_text": ""}
    roster = "\n".join(f"- {h['house']}: people {h['will']['food_word']}, instinct to {h['will']['drive']}"
                       for h in hs)
    p = ("Each of these ant-queens (maws) voices her intent this age — ONE line each, in her own voice, "
         f"driven by her people's state and her instinct.\n{_STYLE}\n\nQUEENS:\n{roster}\n\n"
         "Answer as 'HouseName: <one line>', one per line.")
    return {"maw_text": _ollama(state["host"], state["pmodel"], p, 60, temperature=0.5)}


def _manager_node(state: SagaState) -> Dict[str, Any]:
    wars = [(h["house"], _house_of(state["cur"], h.get("war_target")),
             (h["techs"][0] if h.get("techs") else "spears")) for h in state["houses"] if h.get("at_war")]
    if not wars:
        return {"manager_text": ""}
    roster = "\n".join(f"- {name} marches on {tgt} (their edge: {craft})" for name, tgt, craft in wars)
    p = ("Each war-captain gives ONE battle order against their foe.\n"
         f"{_STYLE}\n\nCAMPAIGNS:\n{roster}\n\nAnswer as 'HouseName: <one order>', one per line.")
    return {"manager_text": _ollama(state["host"], state["pmodel"], p, 60, temperature=0.5)}


def _herald_node(state: SagaState) -> Dict[str, Any]:
    _MOOD = {"forage": "hungry and scattered, hunting food", "danger": "alarmed, scenting a threat",
             "territory": "spreading, claiming ground", "rally": "massing for war"}
    hs = [(h["house"], _MOOD.get((h.get("mood") or {}).get("mood"), (h.get("mood") or {}).get("mood")))
          for h in state["houses"] if h.get("mood")]
    if not hs:
        return {"herald_text": ""}
    roster = "\n".join(f"- {name}: swarm is {desc}" for name, desc in hs)
    p = ("Each herald reports the mood of their swarm — ONE line each.\n"
         f"{_STYLE}\n\nSWARMS:\n{roster}\n\nAnswer as 'HouseName: <one line>', one per line.")
    return {"herald_text": _ollama(state["host"], state["pmodel"], p, 60, temperature=0.5)}


_BANNED = ("sealed", "glass", "tank", "cage", "trapped", "suffocating", "the void", "beyond glass")


def _name_colonies(text: str, cur: Dict[str, Any]) -> str:
    """Replace raw 'Colony N' (the sim's event strings use colony IDs) with the house NAME from the snapshot.
    Uses the clean snapshot names — NOT sim._substitute_houses, which re-doubles the generation numeral."""
    if not text:
        return text
    import re
    idmap = {int(c["id"]): (c.get("house") or f"House {c['id']}") for c in cur.get("colonies", [])}
    return re.sub(r"[Cc]olony (\d+)", lambda m: idmap.get(int(m.group(1)), m.group(0)), text)


def _scrub(text: str, max_sentences: int = 6) -> str:
    """Belt-and-suspenders enforcement the model won't reliably self-apply (SH-quality):
    (1) drop banned cliche phrases ('beyond glass' etc.), (2) drop 'percent', (3) HARD-CAP the sentence count
    so a depth prompt can't run away into a word-salad tail — keep the strong front, drop the padding.
    (Colony-N -> house name is handled by _name_colonies on the events + the final text, NOT here.)"""
    if not text:
        return text
    import re
    for w in _BANNED:
        text = re.sub(r"\s*\b" + re.escape(w) + r"\b", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s*\bpercent\b", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s{2,}", " ", text).replace(" ,", ",").replace(" .", ".").strip()
    sents = re.split(r"(?<=[.!?])\s+", text)                     # keep only the first max_sentences
    return " ".join(sents[:max_sentences]).strip()


def _digest(state: SagaState) -> str:
    """Structured per-house facts — the DEPTH material. Movement (rising/falling) + war pairing + drive +
    food state + craft edge + swarm mood, per living house, ranked. Qualitative (no numbers) so the chronicler
    has concrete specifics to write from without literalizing figures."""
    st = state.get("standings") or {}
    cur = state.get("cur", {})
    houses = sorted(state["houses"], key=lambda h: st.get(h.get("id"), {}).get("rank", 1 << 30))
    lines = []
    for h in houses:
        m = st.get(h.get("id"), {})
        move = {"rising": "RISING", "falling": "FALLING", "steady": "holding", "new": "newly risen"}.get(
            m.get("label", "steady"), "holding")
        will = h.get("will") or {}
        mood = (h.get("mood") or {}).get("mood")
        war = (f"at war with {_house_of(cur, h.get('war_target'))}" if h.get("at_war") else "at peace")
        craft = h["techs"][0] if h.get("techs") else "only spears"
        bits = [move, war]
        if will.get("drive"):
            bits.append(f"bent on {will['drive']}")
        if will.get("food_word"):
            bits.append(f"people {will['food_word']}")
        bits.append(f"armed with {craft}")
        if mood:
            bits.append(f"swarm {mood}")
        lines.append(f"- {h['house']}: " + "; ".join(bits) + ".")
    return "\n".join(lines)


def _chronicler_node(state: SagaState) -> Dict[str, Any]:
    parts = []
    for label, key in (("the maws' will", "maw_text"), ("the war-captains", "manager_text"),
                       ("the swarms (pheromone haze)", "herald_text")):
        v = state.get(key)
        if v:
            parts.append(f"{label}:\n{v}")
    voices = "\n".join(parts) or "the houses are quiet this age"
    prev = (state.get("prev_saga") or "").strip()
    cont = (f"THE PREVIOUS AGE (do NOT restate it — write what has CHANGED since, and carry the threads "
            f"forward):\n{prev}\n\n" if prev else "")
    prompt = (
        "You are the chronicler of an ongoing war between insectoid ant-hive kingdoms — kings, catapults, "
        "tunnels, granaries, priests who read the keeper's signs. Write the NEXT age of the chronicle.\n\n"
        "WRITE WITH DEPTH (this is the point): give each MAJOR house its due — walk the field. For the houses "
        "that matter this age (whoever ROSE or FELL, whoever is at war, starving, or ascendant) say CONCRETELY "
        "what it is doing and why: its war and its foe, its hunger or its hoard, the craft it fights with, the "
        "ambition driving it, the mood of its swarm. Let cause and consequence show (a famine drives a raid; a "
        "craft edge decides a siege).\n\n"
        "STYLE — depth, not word-salad:\n"
        "- 5 to 7 plain declarative sentences. Vary them. Specific and grounded, like a real history.\n"
        "- OPEN on the biggest shift: who rose, who fell.\n"
        "- Use house NAMES exactly as written; NEVER 'Colony 1' or any number/percentage.\n"
        "- No adjective stacking, no purple metaphors, no lists. Never the words: glass, sealed, tank, cage, "
        "trapped, suffocating, void.\n"
        "- Use ONLY the facts below. Do not invent events.\n\n"
        f"{cont}"
        f"THE HOUSES NOW (rank order):\n{_digest(state)}\n\n"
        f"{state.get('board', '')}"
        f"WHAT HAPPENED THIS AGE: {'; '.join(state.get('events') or []) or 'an uneasy lull, no blood spilled'}.\n"
        f"THE HOUSES' OWN VOICES (for colour, quote sparingly):\n{voices}\n")
    raw = _ollama(state["host"], state["rmodel"], prompt, 150, temperature=0.55)
    return {"saga": _scrub(_name_colonies(raw, state.get("cur", {})))}   # name any 'Colony N' the model still writes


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
        clean_events = [_name_colonies(str(e), cur) for e in (events or [])]   # 'Colony N' -> house name upfront
        out = app.invoke({"host": host, "pmodel": point_model, "rmodel": rollup_model,
                          "houses": houses, "cur": cur, "events": clean_events,
                          "board": board, "standings": standings or {}, "thoughts": thoughts,
                          "prev_saga": prev_saga or ""})
        saga = (out or {}).get("saga") or None
        return saga.strip() if saga else None
    except Exception:
        return None
