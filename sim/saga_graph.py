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
import random
import re
import urllib.request
from typing import Any, Dict, List, Optional, Tuple, TypedDict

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
    prev_digest_bits: Dict[int, tuple]
    maw_text: str
    manager_text: str
    herald_text: str
    saga: str
    digest_bits: Dict[int, tuple]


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


_BANNED = ("sealed", "glass", "tank", "cage", "trapped", "suffocating", "the void", "beyond glass",
           "metaphorical", "metaphorically")
# Filler-clause CLASS ban, not single words: empty hedge-negation transitions ("without hesitation or
# metaphorical delay", "without further ado") that read as the model narrating its OWN prose choices
# instead of the tank's events — a distinct word-salad failure mode from adjective-stacked metaphor.
_FILLER_CLAUSE_RE = re.compile(
    r"\s*\bwithout\s+(?:any\s+)?(?:hesitation|delay|pause|further\s+\w+)"
    r"(?:\s+(?:or|nor)\s+(?:\w+\s+)?(?:hesitation|delay|pause))?\b", re.IGNORECASE)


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
    (1) drop banned cliche phrases ('beyond glass' etc.) and empty hedge-negation filler clauses
    ('without hesitation or metaphorical delay'), (2) drop 'percent', (3) HARD-CAP the sentence count
    so a depth prompt can't run away into a word-salad tail — keep the strong front, drop the padding.
    (Colony-N -> house name is handled by _name_colonies on the events + the final text, NOT here.)"""
    if not text:
        return text
    for w in _BANNED:
        text = re.sub(r"\s*\b" + re.escape(w) + r"\b", "", text, flags=re.IGNORECASE)
    text = _FILLER_CLAUSE_RE.sub("", text)
    text = re.sub(r"\s*\bpercent\b", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s{2,}", " ", text).replace(" ,", ",").replace(" .", ".").strip()
    sents = re.split(r"(?<=[.!?])\s+", text)                     # keep only the first max_sentences
    return " ".join(sents[:max_sentences]).strip()


_MOVE_WORDS = {
    "rising": ("RISING", "on the rise", "gaining ground"),
    "falling": ("FALLING", "losing ground", "in decline"),
    "steady": ("holding", "steady", "unchanged in standing"),
    "new": ("newly risen", "freshly arrived", "just reclaimed"),
}
_DRIVE_FRAMES = ("bent on {d}", "driven by {d}", "fixed on {d}")
_FOOD_FRAMES = ("people {w}", "the granary leaves them {w}", "hunger has them {w}")
_CRAFT_FRAMES = ("armed with {c}", "fighting with {c}", "wielding {c}")
_MOOD_FRAMES = ("swarm {m}", "the hive runs {m}", "its pheromones read {m}")


def _vary(pool: Tuple[str, ...], *seed_parts: Any) -> str:
    """Deterministically pick one of several equivalent phrasings, seeded by (house, age, field) so the
    SAME house/age/field always renders the same way (reproducible), but DIFFERENT houses or ages don't
    all collapse onto the identical substring ('word-mapped signals' were fixed 1:1 strings before this,
    which is part of why two different houses in the same qualitative bin read as verbatim-identical
    prose). Uses a LOCAL random.Random seeded from a string (stable across PYTHONHASHSEED, unlike hash())
    -- NEVER the global `random` module, per this file's own purity invariant ('consumes NO RNG')."""
    if len(pool) == 1:
        return pool[0]
    seed = ":".join(str(p) for p in seed_parts)
    return random.Random(seed).choice(pool)


def _digest(state: SagaState) -> Tuple[str, Dict[int, tuple]]:
    """Structured per-house facts — the DEPTH material. Movement (rising/falling) + war pairing + drive +
    food state + craft edge + swarm mood, per living house, ranked. Qualitative (no numbers) so the chronicler
    has concrete specifics to write from without literalizing figures.

    DIFF-AWARE (not a snapshot): each house's underlying bit-tuple is compared against
    `state['prev_digest_bits']` (the previous age's bits, threaded in by the caller). A house whose bits are
    BYTE-IDENTICAL to last age renders a terse 'unchanged' line instead of the full bullet -- feeding the
    chronicler the same full sentence twice in a row is exactly what produced verbatim-repeated prose across
    ages. Returns (digest_text, bits_by_house_id) so the caller can persist `bits_by_house_id` as NEXT age's
    `prev_digest_bits`."""
    st = state.get("standings") or {}
    cur = state.get("cur", {})
    prev_bits = state.get("prev_digest_bits") or {}
    age_key = cur.get("step", 0)
    houses = sorted(state["houses"], key=lambda h: st.get(h.get("id"), {}).get("rank", 1 << 30))
    lines = []
    bits_by_id: Dict[int, tuple] = {}
    for h in houses:
        hid = h.get("id")
        m = st.get(hid, {})
        move_label = m.get("label", "steady")
        will = h.get("will") or {}
        mood = (h.get("mood") or {}).get("mood")
        war_target = h.get("war_target") if h.get("at_war") else None
        craft = h["techs"][0] if h.get("techs") else "only spears"
        bits = (move_label, war_target, will.get("drive"), will.get("food_word"), craft, mood)
        bits_by_id[hid] = bits
        war = (f"at war with {_house_of(cur, war_target)}" if war_target is not None else "at peace")
        if prev_bits.get(hid) == bits:
            # unchanged since last age -- terse line, no restated prose (keeps only war/peace, the one
            # fact most likely to still matter even when nothing else moved)
            lines.append(f"- {h['house']}: unchanged — {war}.")
            continue
        move = _vary(_MOVE_WORDS.get(move_label, _MOVE_WORDS["steady"]), hid, age_key, "move")
        parts = [move, war]
        if will.get("drive"):
            parts.append(_vary(_DRIVE_FRAMES, hid, age_key, "drive").format(d=will["drive"]))
        if will.get("food_word"):
            parts.append(_vary(_FOOD_FRAMES, hid, age_key, "food").format(w=will["food_word"]))
        parts.append(_vary(_CRAFT_FRAMES, hid, age_key, "craft").format(c=craft))
        if mood:
            parts.append(_vary(_MOOD_FRAMES, hid, age_key, "mood").format(m=mood))
        lines.append(f"- {h['house']}: " + "; ".join(parts) + ".")
    return "\n".join(lines), bits_by_id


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
    digest_text, digest_bits = _digest(state)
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
        "- No empty filler transitions narrating your OWN prose choices — never write 'without hesitation', "
        "'without further ado', 'without metaphorical delay', or any variant. State the action; do not comment "
        "on how you are stating it.\n"
        "- Use ONLY the facts below. Do not invent events.\n\n"
        f"{cont}"
        f"THE HOUSES NOW (rank order):\n{digest_text}\n\n"
        f"{state.get('board', '')}"
        f"WHAT HAPPENED THIS AGE: {'; '.join(state.get('events') or []) or 'an uneasy lull, no blood spilled'}.\n"
        f"THE HOUSES' OWN VOICES (for colour, quote sparingly):\n{voices}\n")
    raw = _ollama(state["host"], state["rmodel"], prompt, 150, temperature=0.55)
    return {"saga": _scrub(_name_colonies(raw, state.get("cur", {}))),   # name any 'Colony N' the model still writes
            "digest_bits": digest_bits}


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
               rollup_model: str = ROLLUP_MODEL, prev_saga: str = "",
               prev_digest_bits: Optional[Dict[int, tuple]] = None
               ) -> Tuple[Optional[str], Dict[int, tuple]]:
    """Run the role-agent saga graph; return `(saga_text, digest_bits)`, or `(None, {})` on ANY failure (SH1
    fail-soft) so the caller falls back to the single-call saga. `prev_saga` (the last age's chronicle) threads
    prose continuity; `prev_digest_bits` (the last age's per-house digest bit-tuples, as returned by THIS
    function) threads FACT continuity — a house whose bits are unchanged renders a terse line instead of the
    same full sentence twice, which is what caused verbatim repeats across ages. Callers should persist the
    returned `digest_bits` and pass it back in as `prev_digest_bits` next call. Pure reads of sim; consumes no
    RNG (bits are plain data, no randomness)."""
    try:
        from langgraph.graph import StateGraph, START, END
    except Exception:
        return None, {}
    try:
        houses = _gather(sim, cur)
        if not houses:
            return None, {}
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
                          "prev_saga": prev_saga or "", "prev_digest_bits": prev_digest_bits or {}})
        saga = (out or {}).get("saga") or None
        bits = (out or {}).get("digest_bits") or {}
        return (saga.strip() if saga else None), bits
    except Exception:
        return None, {}
