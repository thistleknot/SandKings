"""MOUSE (SPEC_SAGA_HARNESS SH5) — isolate the saga graph + grounding + Ollama roll-up on a synthetic sim.

Test-in-mice: the REAL component is saga_graph.build_saga (the langgraph graph, the grounding helpers, the
weak-model role tasks, the strong-model roll-up). Feed it a FAITHFUL fake sim exposing exactly the signals the
grounding reads (colony.maw_directive, sim.pheromones.trails) + a synthetic snapshot with varied houses (one at
war, one near-famine, distinct pheromone moods), so we exercise the rule (grounded roles roll up) without a full
game. Reads out: per-model latency, full graph wall time, and the saga text to eyeball for "crunch".
"""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "sim"))
import numpy as np
import saga_graph as sg


class _Maw:
    def __init__(self, food): self.food_stored = float(food); self.alive = True; self.health = 80


class _Col:
    def __init__(self, cid, direc, food):
        self.colony_id = cid; self.maw_directive = np.array(direc, dtype=np.float32); self.maw = _Maw(food)


class _Pher:
    def __init__(self, trails): self.trails = trails


class _Sim:
    def __init__(self, cols, trails): self.colonies = cols; self.pheromones = _Pher(trails)


# 3 houses: Vex-Karn (aggression, at war, rich), Dun-Mor (forage, near-famine), Sel-Ith (verticality, expanding)
W, H, D, NCOL, NCHAN = 4, 4, 2, 3, 4
trails = np.zeros((W, H, D, NCOL, NCHAN), dtype=np.float32)
trails[..., 0, 3] = 5.0     # colony 0 -> RALLY (mustering for war)
trails[..., 1, 0] = 4.0     # colony 1 -> FOOD_TRAIL (foraging, hungry)
trails[..., 2, 2] = 3.0     # colony 2 -> TERRITORY (expanding)
cols = [_Col(0, [0.9, 0.4, 0.2, 0.3, 0, 0, 0], 260),
        _Col(1, [0.2, 0.5, 0.3, 0.9, 0, 0, 0], 12),
        _Col(2, [0.3, 0.6, 0.85, 0.4, 0, 0, 0], 140)]
sim = _Sim(cols, trails)
cur = {"step": 4200, "year": 50, "season": "Growth",
       "colonies": [
           {"id": 0, "house": "Vex-Karn", "alive": True, "at_war": True, "war_target": 1,
            "techs": ["irrigation", "gunpowder"], "territory": 180, "wealth": 90, "units": 14, "food": 260},
           {"id": 1, "house": "Dun-Mor", "alive": True, "at_war": False, "war_target": None,
            "techs": ["masonry"], "territory": 60, "wealth": 20, "units": 9, "food": 12},
           {"id": 2, "house": "Sel-Ith", "alive": True, "at_war": False, "war_target": None,
            "techs": [], "territory": 120, "wealth": 40, "units": 11, "food": 140}]}
events = ["Colony 0 declares war on Colony 1", "Colony 1 raids to survive",   # raw sim strings -> must become names
          "the season turned to Growth", "the sky brought hail"]
thoughts = "Vex-Karn: war, hunger, tunnel; Dun-Mor: forage, flee; Sel-Ith: dig, grow"

print("MOUSE — saga graph (real build_saga on a synthetic grounded sim)\n")

# ---- per-model latency (bounds the interval; picks point vs rollup) ----
for tag, model in (("point ", sg.POINT_MODEL), ("rollup", sg.ROLLUP_MODEL)):
    t0 = time.time()
    out = sg._ollama(sg.DEFAULT_HOST, model, "In one grim sentence, a besieged insect queen voices her will.", 60)
    dt = time.time() - t0
    print(f"  {tag} {model:18s} {dt:5.1f}s  {'OK' if out else 'EMPTY/unreachable'}  {out[:70]!r}")

# ---- grounding sanity (pure, no LLM) ----
print("\ngrounded per-house context (pure reads):")
for h in sg._gather(sim, cur):
    will = h.get("will") or {}
    print(f"  {h['house']:10s} drive={will.get('drive','-'):>12}  food={will.get('food_word','-'):>8}  "
          f"mood={(h.get('mood') or {}).get('mood','-')}  at_war={h['at_war']}")

# ---- AGE 1 ----
from standings import Standings
track = Standings()
st1 = track.update(cur["colonies"])
print("\n=== AGE 1 (graph run) ===")
t0 = time.time()
saga1, bits1 = sg.build_saga(sim, cur, cur, events, standings=st1, thoughts=thoughts)
dt1 = time.time() - t0
print(f"(wall {dt1:.1f}s)\n" + (saga1 or "(None — fail-soft)"))

# ---- AGE 2: Dun-Mor FALLS to famine, Sel-Ith surges -> real standings movement + continuity from saga1 ----
cur2 = {k: v for k, v in cur.items()}
cur2["step"] = 4600
cur2["colonies"] = [dict(c) for c in cur["colonies"]]
cur2["colonies"][1]["alive"] = False                      # Dun-Mor starved out
cur2["colonies"][2]["units"] = 20; cur2["colonies"][2]["territory"] = 260; cur2["colonies"][2]["food"] = 300  # Sel-Ith surges
cols[1].maw.food_stored = 0
st2 = track.update(cur2["colonies"])
events2 = ["Dun-Mor fell", "Sel-Ith rose to hegemon over the terrarium"]
print("\n=== AGE 2 (graph run, continued from AGE 1 + standings movement) ===")
t0 = time.time()
saga2, bits2 = sg.build_saga(sim, cur, cur2, events2, standings=st2,
                             thoughts="Sel-Ith: grow, hold; Vex-Karn: war, hunt",
                             prev_saga=saga1 or "", prev_digest_bits=bits1)
dt2 = time.time() - t0
print(f"(wall {dt2:.1f}s)\n" + (saga2 or "(None — fail-soft)"))
print(f"\nfull graph wall time (age): {dt2:.1f}s  fits ~90s interval:", "YES" if dt2 <= 90 else "NO")
print("continuity check: does AGE 2 open on Sel-Ith's rise / Dun-Mor's fall and carry the thread? (eyeball ^)")
unchanged = [hid for hid, b in bits2.items() if bits1.get(hid) == b]
print(f"digest-diff check: {len(unchanged)} house(s) unchanged AGE1->AGE2 (expect Vex-Karn, untouched by the "
      f"scripted AGE2 edits) -> should render as terse 'unchanged' lines, not repeated full sentences")
sys.exit(0 if (saga1 and saga2) else 1)
