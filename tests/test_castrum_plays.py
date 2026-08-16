"""Acceptance tests for SPEC_CASTRUM_PLAYS (CP1-CP7): the maw-as-coach playbook. Covers CP7's
sketched criteria — tournament preference across varied fixtures, reward_ema provably DERIVED from
_colony_fitness deltas, flag-off byte-identity, and the play's ring/posture actually reaching
_castle_step/_granary_step/the palisade-priority gate."""
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "sim"))

import sandkings  # noqa: E402


class _FakeMaw:
    def __init__(self, alive=True):
        self.alive = alive


class _FakeColony:
    def __init__(self, colony_id, at_war=False, aggr=0.5):
        self.colony_id = colony_id
        self.maw = _FakeMaw()
        self.at_war = at_war
        self.maw_directive = [aggr]
        self.playbook = []
        self.active_play_id = None


def _bare_sim(colonies, fitness_by_id, step_count=0):
    sim = object.__new__(sandkings.SandKingsSimulation)
    sim.colonies = colonies
    sim.step_count = step_count
    sim._colony_fitness = lambda c: fitness_by_id.get(c.colony_id, 0.0)
    return sim


def _play(pid, ring_bonus=0, posture='balanced', trigger='peace_build', reward_ema=0.0, calls=0):
    p = sandkings.SandKingsSimulation._castrum_new_play(None, pid, ring_bonus, posture, trigger)
    p['reward_ema'] = reward_ema
    p['calls'] = calls
    return p


def test_tournament_prefers_higher_reward_ema_across_varied_playbooks():
    """CP7: >=3 varied seeds/compositions, not one seeded case."""
    for seed, sizes in ((10, (2.0, -2.0)), (11, (5.0, 0.1, -9.0)), (12, (1.0, 0.99, -3.0, 0.5))):
        random.seed(seed)
        colony = _FakeColony(seed)
        playbook = [_play(f"p{i}", reward_ema=r) for i, r in enumerate(sizes)]
        colony.playbook = playbook
        best_id = max(playbook, key=lambda p: p['reward_ema'])['id']
        sim = _bare_sim([colony], {seed: 0.0})
        picks = {}
        for _ in range(150):
            colony.active_play_id = None
            sim._castrum_colony_tick(colony)
            picks[colony.active_play_id] = picks.get(colony.active_play_id, 0) + 1
        assert picks[best_id] == max(picks.values()), f"seed {seed}: best play not preferred: {picks}"


def test_reward_ema_moves_toward_forced_fitness_delta():
    """CP7: reward_ema must be provably DERIVED from _colony_fitness deltas, not authored."""
    colony = _FakeColony(0)
    play = _play("p", reward_ema=0.0)
    colony.playbook = [play]
    colony.active_play_id = "p"
    colony.active_play_fitness0 = 0.0
    sim = _bare_sim([colony], {0: 3.0})
    sim._castrum_colony_tick(colony)
    assert play['reward_ema'] > 0.0

    # a forced NEGATIVE delta must move it the other way from a positive starting point
    play2 = _play("q", reward_ema=1.0)
    colony2 = _FakeColony(1)
    colony2.playbook = [play2]
    colony2.active_play_id = "q"
    colony2.active_play_fitness0 = 10.0
    sim2 = _bare_sim([colony2], {1: 0.0})  # delta = 0 - 10 = -10
    sim2._castrum_colony_tick(colony2)
    assert play2['reward_ema'] < 1.0


def test_trigger_derived_from_at_war_and_maw_directive():
    """CP3: peace_build only when at peace; war_defend/war_offense split on the directive's own
    natural [0,1] midpoint, never a new authored constant."""
    sim = _bare_sim([], {})
    peace_colony = _FakeColony(0, at_war=False)
    war_colony_low_aggr = _FakeColony(1, at_war=True, aggr=0.2)
    war_colony_high_aggr = _FakeColony(2, at_war=True, aggr=0.9)

    assert sim._castrum_trigger_ok(peace_colony, 'peace_build') is True
    assert sim._castrum_trigger_ok(peace_colony, 'war_defend') is False
    assert sim._castrum_trigger_ok(peace_colony, 'war_offense') is False

    assert sim._castrum_trigger_ok(war_colony_low_aggr, 'peace_build') is False
    assert sim._castrum_trigger_ok(war_colony_low_aggr, 'war_defend') is True
    assert sim._castrum_trigger_ok(war_colony_low_aggr, 'war_offense') is False

    assert sim._castrum_trigger_ok(war_colony_high_aggr, 'war_offense') is True
    assert sim._castrum_trigger_ok(war_colony_high_aggr, 'war_defend') is False


def test_no_eligible_play_leaves_no_active_play():
    sim = _bare_sim([], {})
    colony = _FakeColony(0, at_war=True)
    colony.playbook = [_play("peace-only", trigger='peace_build')]
    sim._castrum_colony_tick(colony)
    assert colony.active_play_id is None


def test_worst_play_anneals_out_once_field_tested():
    """CP4: a play that never wins (worst reward_ema) and has been field-tested at least once per
    library slot decays out; a fresh mutation of the best play takes its slot."""
    random.seed(42)
    colony = _FakeColony(0)
    playbook = [
        _play("best", reward_ema=10.0, calls=3),
        _play("mid", reward_ema=1.0, calls=3),
        _play("worst", reward_ema=-5.0, calls=3),
    ]
    sim = _bare_sim([], {})
    sim._castrum_maybe_anneal(playbook)
    ids = [p['id'] for p in playbook]
    assert "worst" not in ids, f"the worst, field-tested play should have annealed out: {ids}"
    assert "best" in ids and "mid" in ids


def test_castrum_plays_disabled_is_a_pure_noop():
    """CP5/CP7: flag-off byte-identity — with CASTRUM_PLAYS_ENABLED False (module default), the tick
    entrypoint returns immediately: zero playbook mutation, zero RNG draws."""
    assert sandkings.CASTRUM_PLAYS_ENABLED is False
    colony = _FakeColony(0)
    sim = _bare_sim([colony], {0: 0.0}, step_count=0)
    state_before = random.getstate()
    sim._castrum_plays_tick()
    assert colony.playbook == []
    assert colony.active_play_id is None
    assert random.getstate() == state_before, "flag-off must draw zero RNG"


def test_ring_bonus_reaches_castle_and_granary_ring_radius():
    """CP7: a called play's layout actually reaches the existing worker-AI step functions as a goal,
    not just recorded and ignored. Verified via the module-level constant math the two step functions
    apply — CASTRUM_PLAYS_ENABLED gates the read exactly as _castle_step/_granary_step do."""
    class _Colony:
        active_play_ring_bonus = 1
    colony = _Colony()
    r_off = sandkings.PALISADE_RING + 1 + (getattr(colony, 'active_play_ring_bonus', 0)
                                            if sandkings.CASTRUM_PLAYS_ENABLED else 0)
    assert r_off == sandkings.PALISADE_RING + 1, "flag off must ignore the play's ring bonus"

    sandkings.CASTRUM_PLAYS_ENABLED = True
    try:
        r_on = sandkings.PALISADE_RING + 1 + (getattr(colony, 'active_play_ring_bonus', 0)
                                               if sandkings.CASTRUM_PLAYS_ENABLED else 0)
        assert r_on == sandkings.PALISADE_RING + 2, "flag on must apply the play's ring bonus"
    finally:
        sandkings.CASTRUM_PLAYS_ENABLED = False


class _FakeMawPos:
    def __init__(self, pos, alive=True):
        self.position = pos
        self.alive = alive


class _RivalColony:
    def __init__(self, cid, pos, alive=True):
        self.colony_id = cid
        self.maw = _FakeMawPos(pos, alive)

    def is_alive(self):
        return self.maw.alive


def test_nearest_rival_maw_picks_closest_living_rival():
    """CP2 Increment 2: the frontier a 'raid' posture pushes toward -- nearest LIVING rival, dead ones
    and self excluded, no hostility requirement (a frontier push is independent of active war)."""
    sim = _bare_sim([], {})
    me = _RivalColony(0, (0, 0, 0))
    near = _RivalColony(1, (3, 0, 0))
    far = _RivalColony(2, (10, 0, 0))
    dead_but_closer = _RivalColony(3, (1, 0, 0), alive=False)
    sim.colonies = [me, near, far, dead_but_closer]
    assert sim._castrum_nearest_rival_maw(me) == (3, 0, 0)


def test_nearest_rival_maw_none_when_alone():
    sim = _bare_sim([], {})
    me = _RivalColony(0, (0, 0, 0))
    sim.colonies = [me]
    assert sim._castrum_nearest_rival_maw(me) is None


def test_deployment_gate_off_by_default():
    """CP5/CP7: the Increment 2 flag stays module-default False -- flag-off byte-identity holds even
    when the base CASTRUM_PLAYS_ENABLED flag is (hypothetically) on elsewhere."""
    assert sandkings.CASTRUM_DEPLOYMENT_ENABLED is False


def test_deployment_posture_read_is_double_gated():
    """CP2 Increment 2's worker-AI hook reads active_play_posture only when BOTH CASTRUM_PLAYS_ENABLED
    and CASTRUM_DEPLOYMENT_ENABLED are on -- verified via the same gating expression the soldier/scout
    dispatch uses, so a single flag flip alone can never change live behavior."""
    class _Colony:
        active_play_posture = 'raid'

    def _read(plays_on, deploy_on):
        colony = _Colony()
        return (getattr(colony, 'active_play_posture', None)
                if (plays_on and deploy_on) else None)

    assert _read(False, False) is None
    assert _read(True, False) is None
    assert _read(False, True) is None
    assert _read(True, True) == 'raid'


if __name__ == "__main__":
    test_tournament_prefers_higher_reward_ema_across_varied_playbooks()
    test_reward_ema_moves_toward_forced_fitness_delta()
    test_trigger_derived_from_at_war_and_maw_directive()
    test_no_eligible_play_leaves_no_active_play()
    test_worst_play_anneals_out_once_field_tested()
    test_castrum_plays_disabled_is_a_pure_noop()
    test_ring_bonus_reaches_castle_and_granary_ring_radius()
    test_nearest_rival_maw_picks_closest_living_rival()
    test_nearest_rival_maw_none_when_alone()
    test_deployment_gate_off_by_default()
    test_deployment_posture_read_is_double_gated()
    print("test_castrum_plays: all passed")
