"""Mouse-first harness (SPEC_CASTRUM_PLAYS CP7): isolates JUST the play-selection tournament loop,
no full sim, across varied synthetic playbook compositions -- per this repo's mouse-model-testing
convention (isolate a mechanic in a small standalone harness before wiring into the full game).

Run: python tools/mouse_castrum_plays.py
"""
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "sim"))

import sandkings  # noqa: E402


class _FakeMaw:
    alive = True


class _FakeColony:
    """The minimal surface _castrum_colony_tick actually reads/writes -- no world, no units."""
    def __init__(self, colony_id, at_war=False, aggr=0.5, power=1.0):
        self.colony_id = colony_id
        self.maw = _FakeMaw()
        self.at_war = at_war
        self.maw_directive = [aggr]
        self.territory = set()
        self.generation = 1
        self._power = power


def _sim_with_fitness(colonies, fitness_by_id):
    sim = object.__new__(sandkings.SandKingsSimulation)
    sim.colonies = colonies
    sim.step_count = 0
    sim._colony_fitness = lambda c: fitness_by_id[c.colony_id]
    return sim


def battery():
    cases_passed = 0

    # Case 1: a playbook with one play already proven better must win the tournament more often
    # than chance across many trials (fixed seed for reproducibility).
    random.seed(1)
    colony = _FakeColony(0)
    playbook = [
        sandkings.SandKingsSimulation._castrum_new_play(None, "good", 0, "balanced", "peace_build"),
        sandkings.SandKingsSimulation._castrum_new_play(None, "bad", 0, "balanced", "peace_build"),
        sandkings.SandKingsSimulation._castrum_new_play(None, "mid", 0, "balanced", "peace_build"),
    ]
    playbook[0]['reward_ema'] = 10.0
    playbook[1]['reward_ema'] = -5.0
    playbook[2]['reward_ema'] = 1.0
    colony.playbook = playbook
    colony.active_play_id = None
    sim = _sim_with_fitness([colony], {0: 0.0})
    picks = {}
    for _ in range(200):
        colony.active_play_id = None
        sim._castrum_colony_tick(colony)
        picks[colony.active_play_id] = picks.get(colony.active_play_id, 0) + 1
    assert picks.get('good', 0) > picks.get('bad', 0), f"tournament did not prefer the fitter play: {picks}"
    print(f"[case 1] tournament pick counts over 200 draws: {picks}  (PASS)")
    cases_passed += 1

    # Case 2: a forced positive fitness delta over a play's window must raise its reward_ema.
    random.seed(2)
    colony2 = _FakeColony(1)
    play = sandkings.SandKingsSimulation._castrum_new_play(None, "p", 0, "balanced", "peace_build")
    colony2.playbook = [play]
    colony2.active_play_id = "p"
    colony2.active_play_fitness0 = 0.0
    sim2 = _sim_with_fitness([colony2], {1: 5.0})  # forced +5.0 delta
    before = play['reward_ema']
    sim2._castrum_colony_tick(colony2)
    after = play['reward_ema']
    assert after > before, f"reward_ema did not move toward the forced positive delta: {before} -> {after}"
    print(f"[case 2] reward_ema moved {before:.3f} -> {after:.3f} on a forced +5.0 fitness delta (PASS)")
    cases_passed += 1

    # Case 3: an at-war colony with only a peace_build play in its library has NO eligible play.
    random.seed(3)
    colony3 = _FakeColony(2, at_war=True)
    colony3.playbook = [sandkings.SandKingsSimulation._castrum_new_play(None, "peace-only", 0, "balanced",
                                                                          "peace_build")]
    colony3.active_play_id = None
    sim3 = _sim_with_fitness([colony3], {2: 0.0})
    sim3._castrum_colony_tick(colony3)
    assert colony3.active_play_id is None, "an at-war colony must not call a peace_build-only play"
    print("[case 3] at-war colony with a peace_build-only library correctly calls nothing (PASS)")
    cases_passed += 1

    print(f"\nmouse_castrum_plays: {cases_passed}/3 cases passed")


if __name__ == "__main__":
    battery()
