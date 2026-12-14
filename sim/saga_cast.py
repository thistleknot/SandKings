"""Live AI commentary for SandKings (SPEC_STORY_LOG companion) — snapshot the sim, narrate the delta via a local
Ollama model, sportscaster-style. Shared by the in-viewer B-broadcast screen (`CasterThread`) and the standalone
`tools/saga_watcher.py` (log tailer). Fail-soft: no Ollama / any HTTP error → a quiet, empty feed; the game and the
viewer run identically without it. Pure reads only (story_log.snapshot consumes no RNG), so commentary never
perturbs the simulation.
"""
import json
import re
import threading
import time
import urllib.request

DEFAULT_MODEL = "qwen3.5-oc:4b"       # fast NON-thinking 4b (~14s/call, richer prose than 2b). The reasoning-
#   thinking-256k 4b/9b variants run >120s (huge think pass) and would freeze the live tick — avoid those. Fail-soft.
DEFAULT_HOST = "127.0.0.1:11434"
_STOP_SIGNS = ("<think>", "</think>")
# SPEC_SAGA_HARNESS SH6 follow-up (2026-07-26, user report): the fallback path had NO purple-prose/filler
# scrub at all (unlike saga_graph._scrub) — belt-and-suspenders mirror of saga_graph.py's own
# _FILLER_CLAUSE_RE, kept duplicated (not imported) since saga_graph pulls langgraph and this module must
# stay dependency-free (SH1's fail-soft boundary).
_FILLER_CLAUSE_RE = re.compile(
    r"\s*\bwithout\s+(?:any\s+)?(?:hesitation|delay|pause|further\s+\w+)"
    r"(?:\s+(?:or|nor)\s+(?:\w+\s+)?(?:hesitation|delay|pause))?\b", re.IGNORECASE)


def standings(rec):
    """Full per-house line so the chronicler can discuss ANY stat: population, granary (food), maw health, priests
    (worshippers), techs, comprehension, madness, faith, and war state."""
    out = []
    for c in rec.get("colonies", []):
        if not c.get("alive"):
            continue
        flags = []
        if c.get("enlightened"):
            flags.append("enlightened")
        if c.get("breached"):
            flags.append("breached")
        if c.get("madness", 0) > 0.5:
            flags.append("MAD")
        if c.get("wrath"):
            flags.append("under the keeper's WRATH")
        out.append(
            f"{c['house']}(gen{c['gen']}: {c['units']} units, granary {c.get('food', 0):.0f}, "
            f"territory {c.get('territory', 0)}, wealth {c.get('wealth', 0):.0f}, "
            f"maw-health {c['maw_hp']}, {c.get('priests', 0)} priests, {len(c.get('techs', []))} techs, "
            f"comprehension {c.get('confidence', 0):.2f}, faith {c.get('keeper', 0.5):.2f}, "
            f"{'at war' if c.get('at_war') else 'at peace'}"
            f"{'; ' + ', '.join(flags) if flags else ''})")
    return "; ".join(out)


def delta(prev, cur):
    """Concrete events between two snapshots — the load-bearing 'what happened' the model narrates."""
    ev = []
    pa = {c["id"]: c for c in prev.get("colonies", [])}
    for c in cur.get("colonies", []):
        p = pa.get(c["id"])
        if not p:
            continue
        if p.get("alive") and not c.get("alive"):
            ev.append(f"{c['house']} fell")
        if not p.get("alive") and c.get("alive"):
            ev.append(f"{c['house']} rose again through succession (gen {c['gen']})")
        if not p.get("enlightened") and c.get("enlightened"):
            ev.append(f"{c['house']} became enlightened")
        if p.get("war_target") != c.get("war_target") and c.get("at_war"):
            tgt = next((x["house"] for x in cur.get("colonies", []) if x["id"] == c.get("war_target")), "a rival")
            ev.append(f"{c['house']} declared war on {tgt}")
        if len(c.get("techs", [])) > len(p.get("techs", [])):
            new = set(c.get("techs", [])) - set(p.get("techs", []))
            ev.append(f"{c['house']} discovered {', '.join(sorted(new))}")
    if cur.get("hegemon") != prev.get("hegemon") and cur.get("hegemon") is not None:
        h = next((x["house"] for x in cur.get("colonies", []) if x["id"] == cur["hegemon"]), f"colony {cur['hegemon']}")
        ev.append(f"{h} rose to hegemon over the terrarium")
    if cur.get("season") != prev.get("season"):
        ev.append(f"the season turned to {cur.get('season')}")
    if cur.get("weather"):
        ev.append(f"the sky brought {', '.join(cur['weather'])}")
    return ev


def narrate(host, model, prev, cur, events, thoughts="", movement=None, prev_saga=""):
    """Return 2-4 sentences calling the ROLLING WINDOW between BEFORE and NOW, or '' on any failure (fail-soft).
    The LLM is shown both states, a ranked standings-movement table (SL5), and deciphers the movement — who
    leads, who is rising, who is falling. `movement` is a `standings.Standings.update` result. `prev_saga` (the
    last age's text, from EITHER this function or the graph path) threads the same continuity instruction
    saga_graph._chronicler_node uses, so a silent graph failure doesn't degrade to a memory-less fallback that
    repeats itself across ages."""
    wx = ", ".join(cur.get("weather", [])) or "clear skies"
    cond = (f"weather: {wx}; water {int(cur.get('water', 0.6) * 100)}%"
            + ("; DROUGHT (the keeper withholds)" if cur.get("drought") else "")
            + (f"; dole {int(cur.get('dole', 1.0) * 100)}%"))
    board = ""
    if movement:
        from standings import format_standings
        tbl = format_standings(cur.get("colonies", []), movement)
        if tbl:
            board = ("STANDINGS (▲ rising / ▼ falling / – steady this age):\n" + tbl + "\n")
    prev_age = (prev_saga or "").strip()
    cont = (f"THE PREVIOUS AGE (do NOT restate it — write what has CHANGED since):\n{prev_age}\n\n"
            if prev_age else "")
    prompt = (
        "You chronicle the AGES of a MEDIEVAL terrarium of sentient insectoid colonies — ant-hives with kings, "
        "priests, catapults, tunnels, granaries, water and weather and tech (irrigation, gunpowder). They live out "
        "war and survival, life and death, sealed in a tank they cannot leave (do not dwell on the glass). Each "
        "report covers ONE AGE (a span of steps). NO sci-fi/space, no sport words (ball/match/score). Do NOT invent "
        "events not in the data below.\n\n"
        "Discuss EVERYTHING salient this age — the balance of power (who gained ground, who is falling), the battles, "
        "the WEATHER and WATER and DROUGHT, artifacts unearthed, creature encounters, contracts and truces, the "
        "keeper's WRATH and any madness, births and deaths, discoveries — anything the data shows. 3-5 grim, vivid "
        "sentences. Name the houses; ground it in the tank (sand, tunnels, the maw). No lists. No adjective "
        "stacking, no purple metaphors. No empty filler transitions narrating your OWN prose choices — never "
        "write 'without hesitation', 'without further ado', 'without metaphorical delay', or any variant. State "
        "the action; do not comment on how you are stating it.\n\n"
        f"{cont}"
        f"THE AGE: Year {cur.get('year')}, {cur.get('season')} season, steps {prev.get('step')}->{cur.get('step')}.\n"
        f"CONDITIONS: {cond}.\n"
        f"{board}"
        f"START OF AGE: {standings(prev)}\n"
        f"NOW:          {standings(cur)}\n"
        f"HAPPENINGS THIS AGE: {'; '.join(events) if events else 'an uneasy lull, no blood spilled'}.\n"
        f"THOUGHTS (what each house brooded on): {thoughts or 'inscrutable'}.\n"
    )
    body = json.dumps({"model": model, "prompt": prompt, "stream": False, "think": False,
                       "options": {"temperature": 0.8}}).encode()
    req = urllib.request.Request(f"http://{host}/api/generate", body, {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            txt = json.loads(r.read())["response"]
    except Exception:
        return ""
    for s in _STOP_SIGNS:                       # strip <think> from reasoning models
        if s in txt:
            txt = txt.split(s)[-1] if s == "</think>" else txt.split(s)[0]
    txt = _FILLER_CLAUSE_RE.sub("", txt)         # belt-and-suspenders: the model won't reliably self-apply this
    txt = re.sub(r"\s{2,}", " ", txt).replace(" ,", ",").replace(" .", ".")
    return txt.strip()


class CasterThread(threading.Thread):
    """Daemon that narrates the live sim into a shared deque of (step, year, season, text). Every `interval` seconds
    it snapshots the sim (pure read), narrates the delta since the last snapshot, and appends any commentary. All
    errors are swallowed (fail-soft) — a missing Ollama just yields an empty feed, never a crash or a game stall."""

    def __init__(self, sim, out, model=DEFAULT_MODEL, host=DEFAULT_HOST, interval=40.0,
                 is_active=None, lock=None):
        super().__init__(daemon=True)
        self.sim, self.out = sim, out
        self.model, self.host, self.interval = model, host, float(interval)
        self.is_active = is_active            # callable -> only narrate when the B screen is open (else idle: zero
        self.lock = lock                      #   contention, so the sim never stutters unless you're watching)
        self._prev = None
        self._stop = False
        self._stop_event = threading.Event()
        self._last_saga = ""                  # SPEC_SAGA_HARNESS: previous age's chronicle -> continuity
        self._last_digest_bits = {}           # previous age's per-house digest bits -> fact-level diff continuity
        from standings import Standings        # SL5: quantitative rank + momentum for the live prompt
        self._standings = Standings()

    def stop(self):
        self._stop = True
        self._stop_event.set()

    def _capture(self):
        """Snapshot the sim UNDER the stepper's lock (so it never races/steals GIL time mid-mutation — the cause of
        the step stutter), with `events` spanning the whole rolling window (since the last capture's step), plus each
        alive colony's J-lens thoughts. Returns (snapshot, thoughts_str). Pure read."""
        from story_log import snapshot
        since = self._prev.get("step") if self._prev else None

        def grab():
            snap = snapshot(self.sim, since_step=since)       # events over (since, now] = the window's battles
            return snap, self._gather_thoughts()

        if self.lock is not None:
            with self.lock:
                return grab()
        return grab()

    def _gather_thoughts(self):
        """Each alive colony's J-lens standout thoughts (the neural read-out — 'who was thinking what'). Fail-soft."""
        out = []
        try:
            for c in getattr(self.sim, "colonies", []):
                if not getattr(getattr(c, "maw", None), "alive", False):
                    continue
                words, treach = self.sim.colony_thoughts(c)
                if words:
                    out.append(f"{getattr(c, 'house', c.colony_id)}: {', '.join(w for w, _ in words[:4])}"
                               + (" (treacherous)" if treach > 0.5 else ""))
        except Exception:
            return ""
        return "; ".join(out)

    def run(self):
        # ASYNC by construction: this is a daemon thread. The game NEVER waits for a narration — the sim steps on its
        # own thread while an Ollama call is in flight (urllib releases the GIL during the socket wait), and each
        # result is appended to `out` STAMPED with its window (step/year/season) when it returns. The log always
        # accrues; the game runs at full speed.
        try:
            from story_log import snapshot  # noqa: F401 — import-guard only
        except Exception:
            return
        while not self._stop:
            if self._stop_event.wait(self.interval):
                break
            if self._stop:
                break
            try:
                cur, thoughts = self._capture()
            except Exception:
                continue
            if self._prev is None:
                self._prev = cur
                continue
            # HARDEN: the ENTIRE narration body is guarded so ONE bad iteration (a delta/standings/graph/narrate
            # error) can never kill this daemon — a dead thread means permanent "no commentary yet". A failure
            # prints one breadcrumb and the loop keeps going next interval.
            try:
                events = delta(self._prev, cur) + list(cur.get("events", []))  # structural moves ++ the drama
                st = self._standings.update(cur.get("colonies", []))           # SL5: rising/falling this age
                # SPEC_SAGA_HARNESS: try the grounded role-agent graph (advanced); fail-soft -> single call.
                text = None
                try:
                    import saga_graph
                    text, bits = saga_graph.build_saga(self.sim, self._prev, cur, events, standings=st,
                                                       thoughts=thoughts, host=self.host,
                                                       prev_saga=self._last_saga,
                                                       prev_digest_bits=self._last_digest_bits)
                    if text:
                        self._last_digest_bits = bits    # fact-level diff continuity for next age
                except Exception as e:
                    print(f"[caster] graph saga failed ({type(e).__name__}: {e}); falling back to single call")
                    text = None
                if not text:
                    text = narrate(self.host, self.model, self._prev, cur, events, thoughts, movement=st,
                                   prev_saga=self._last_saga)
                if text:
                    self.out.append((cur.get("step"), cur.get("year"), cur.get("season"), text))
                    self._last_saga = text                        # thread continuity into the next age
            except Exception as e:
                print(f"[caster] narration iteration failed ({type(e).__name__}: {e}); continuing")
            self._prev = cur
