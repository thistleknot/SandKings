"""SPEC_STORY_LOG SL5 — turn-over-turn standings & momentum (who is rising vs falling).

Pure, deterministic (no RNG), torch-free. Consumes snapshot `colonies` rows (the story_log.snapshot /
build_state shape) and classifies each alive house as rising/falling/steady by its turn-over-turn change
in a scale-free composite STRENGTH, judged against the cross-house spread of those changes.

No authored threshold (TOP rule): rising/falling is a MEDIAN SPLIT of the field's momentum deltas (the
repo's median-bifurcation pattern) — a house rises if it out-moved the median mover this turn, falls if
it under-moved it, and the pivot house(s) at the median are steady. The split is relative to the pack,
so it stays informative even when the whole terrarium is booming or starving together, and it carries
zero tuning constants. Turn-over-turn only: it stores just the prior rank + strength, so there is no
window-length constant either.
"""
from statistics import median
from typing import Any, Dict, List

# Metrics folded into STRENGTH. Each is normalized by the window max (scale-free 0..1) then summed, so
# no metric's raw units dominate the composite. All are read flat off the enriched _colony_row.
_METRICS = ("units", "food", "territory", "wealth", "maw_hp")

_SYM = {"rising": "▲", "falling": "▼", "steady": "–", "new": "•"}


def _strength(rows: List[Dict[str, Any]]) -> Dict[int, float]:
    """Scale-free STRENGTH per alive house: sum over metrics of (metric / metric's window max)."""
    alive = [c for c in rows if c.get("alive")]
    maxes = {m: max((float(c.get(m, 0) or 0) for c in alive), default=0.0) for m in _METRICS}
    out: Dict[int, float] = {}
    for c in alive:
        s = 0.0
        for m in _METRICS:
            mx = maxes[m]
            if mx > 0:
                s += float(c.get(m, 0) or 0) / mx
        out[int(c["id"])] = s
    return out


class Standings:
    """Turn-over-turn rank + momentum. `update(rows)` returns `{id: {rank, drank, momentum, label,
    strength}}` and remembers this turn as the baseline for the next. Deterministic; safe to call once
    per narration."""

    def __init__(self) -> None:
        self._prev: Dict[int, tuple] = {}  # id -> (rank, strength)

    def update(self, rows: List[Dict[str, Any]]) -> Dict[int, Dict[str, Any]]:
        strength = _strength(rows)
        order = sorted(strength, key=lambda i: -strength[i])
        rank = {i: k + 1 for k, i in enumerate(order)}
        deltas = {i: strength[i] - self._prev[i][1] for i in strength if i in self._prev}
        med = median(deltas.values()) if deltas else 0.0   # the field's median mover (the split pivot)
        result: Dict[int, Dict[str, Any]] = {}
        for i in strength:
            d = deltas.get(i)
            if d is None:                       # first sighting -> no baseline to move against
                label, mom, drank = "new", 0.0, 0
            else:
                mom, drank = d, self._prev[i][0] - rank[i]  # drank > 0 == climbed the ladder
                if d > med:                     # out-moved the median mover -> rising
                    label = "rising"
                elif d < med:                   # under-moved it -> falling
                    label = "falling"
                else:                           # the pivot house(s) at the median -> steady
                    label = "steady"
            result[i] = {"rank": rank[i], "drank": drank, "momentum": round(mom, 4),
                         "label": label, "strength": round(strength[i], 4)}
        self._prev = {i: (rank[i], strength[i]) for i in strength}
        return result


def format_standings(rows: List[Dict[str, Any]], st: Dict[int, Dict[str, Any]]) -> str:
    """A compact ranked movement table for an LLM prompt: rank, momentum symbol, ladder movement, and the
    load-bearing metrics. `rows` = colony dicts, `st` = a `Standings.update` result."""
    alive = [c for c in rows if c.get("alive")]
    alive.sort(key=lambda c: st.get(int(c["id"]), {}).get("rank", 1 << 30))
    lines = []
    for c in alive:
        s = st.get(int(c["id"]), {})
        sym = _SYM.get(s.get("label", "new"), "–")
        dr = int(s.get("drank", 0))
        mv = f" (climbed {dr})" if dr > 0 else (f" (fell {-dr})" if dr < 0 else "")
        house = c.get("house") or f"colony {c['id']}"
        lines.append(
            f"#{s.get('rank', '?')} {sym} {house}{mv}: {c.get('units', 0)} units, "
            f"food {float(c.get('food', 0)):.0f}, territory {c.get('territory', 0)}, "
            f"wealth {float(c.get('wealth', 0)):.0f}")
    return "\n".join(lines)
