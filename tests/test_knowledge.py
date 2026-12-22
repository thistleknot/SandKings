"""Acceptance tests for the colony claim lifecycle (REQ-031; UC-105 trial, relay and retention rules).

Spec: .specs/reqs/requirements.md REQ-031; .specs/use_cases/system_use_cases/UC-105-follow-houses-and-communication.md
Task: TC-2 (crop trials, bounded claims), TC-5 (gift relay, gate) in .tmp/plan.md TheCity follow-on.

Preconditions: numpy; seeded sims. Failure modes covered: seed cost mis-recorded, outcome inferred from a timer,
duplicate evidence, unbounded retention, replaced plot or retired holder leaking trials, relay on refusal,
old checkpoints without the lazy state, and gate-off state allocation.
"""

import contextlib
import os
import pickle
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "sim"))

import numpy as np

import sandkings
from sandkings import SandKing, SandKingsSimulation, UnitType, VoxelType, SEASON_LENGTH

NON_OASIS = (3, 3)


def make_sim(seed: int = 71, ncol: int = 3) -> SandKingsSimulation:
    random.seed(seed)
    np.random.seed(seed)
    sim = SandKingsSimulation(width=48, height=36, depth=12, num_colonies=ncol)
    sim.harsh = True
    for c in sim.colonies:
        c.units.clear()
    return sim


@contextlib.contextmanager
def knowledge_on():
    """Flip the gate for one test and restore it, so suites do not leak state."""
    before = sandkings.COLONY_KNOWLEDGE_ENABLED
    sandkings.COLONY_KNOWLEDGE_ENABLED = True
    try:
        yield
    finally:
        sandkings.COLONY_KNOWLEDGE_ENABLED = before


def tilled_plot(sim, colony, xy=NON_OASIS):
    """An owned TILLED plot over open air plus an adjacent worker; returns (plot, worker)."""
    px, py = xy
    pz = sim.world.surface_z(px, py) + 1
    sim.world.voxels[px, py, pz] = VoxelType.TILLED.value
    sim.world.voxels[px, py, pz + 1] = VoxelType.AIR.value
    sim.world.ownership[px, py, pz] = colony.colony_id
    worker = SandKing(colony.colony_id, (px + 1, py, pz), UnitType.WORKER)
    colony.units.append(worker)
    return (px, py, pz), worker


def sow(sim, colony, xy=NON_OASIS):
    plot, worker = tilled_plot(sim, colony, xy)
    colony.maw.food_stored = 100.0
    before = colony.maw.food_stored
    assert sim._farm_step(worker, colony)
    return plot, before - colony.maw.food_stored


def only_record(sim, colony):
    claims = sim._knowledge()['holders'][sim._holder_id(colony)]
    (claim,) = claims.values()
    (rec,) = claim.values()
    return rec


def test_sowing_registers_trial_with_actual_seed_cost():
    with knowledge_on():
        sim = make_sim()
        colony = sim.colonies[0]
        plot, paid = sow(sim, colony)
        assert paid > 0
        rec = only_record(sim, colony)
        assert rec['cost'] == paid, "recorded cost is the actual debit"
        assert rec['outcome'] is None, "pending until a crop transition is observed"
        assert (rec['season'], rec['oasis']) == (sim.season_index(), False)
        assert sim._knowledge()['pending'][plot] == (rec['id'], sim._holder_id(colony))


def test_ripe_outcome_requires_observed_transition_not_timer():
    with knowledge_on():
        sim = make_sim()
        colony = sim.colonies[0]
        plot, _ = sow(sim, colony)
        sim.step_count = 5                      # Flood season; far from ripe
        sim._grow_crops()
        assert only_record(sim, colony)['outcome'] is None, "growing is not an outcome"
        sim._crops()[plot] = 10 ** 6            # ripening threshold crossed on the next growth tick
        sim._grow_crops()
        assert sim.world.voxels[plot] == VoxelType.CROP_RIPE.value
        assert only_record(sim, colony)['outcome'] == 'ripe'
        assert plot not in sim._knowledge()['pending']


def test_frost_outcome_on_chill_season():
    with knowledge_on():
        sim = make_sim()
        colony = sim.colonies[0]
        plot, _ = sow(sim, colony)
        sim.step_count = 3 * SEASON_LENGTH
        assert sim.season_index() == 3
        sim._grow_crops()
        assert sim.world.voxels[plot] == VoxelType.SAND.value
        assert only_record(sim, colony)['outcome'] == 'frost'


def test_destroyed_outcome_when_crop_vanishes_other_route():
    with knowledge_on():
        sim = make_sim()
        colony = sim.colonies[0]
        plot, _ = sow(sim, colony)
        sim.world.voxels[plot] = VoxelType.AIR.value      # e.g. fire burnt it
        sim._crops().pop(plot, None)                       # removed outside _grow_crops
        sim._grow_crops()
        assert only_record(sim, colony)['outcome'] == 'destroyed'
        assert not sim._knowledge()['pending']


def test_buried_crop_is_destroyed_not_ripe():
    with knowledge_on():
        sim = make_sim()
        colony = sim.colonies[0]
        plot, _ = sow(sim, colony)
        x, y, z = plot
        sim.world.voxels[x, y, z + 1] = VoxelType.SAND.value
        sim._grow_crops()
        assert only_record(sim, colony)['outcome'] == 'destroyed'


def test_duplicate_evidence_counts_once_and_pending_upgrades():
    with knowledge_on():
        sim = make_sim()
        a, b = sim.colonies[0], sim.colonies[1]
        rec = {'id': 7, 'season': 0, 'oasis': False, 'cost': 5.0, 'step': 1,
               'origin': sim._holder_id(a), 'outcome': None}
        hb = sim._holder_id(b)
        assert sim._remember_trial(hb, rec) is True
        assert sim._remember_trial(hb, rec) is False, "same trial id is one observation"
        assert sim._remember_trial(hb, dict(rec, outcome='ripe')) is False
        (claim,) = sim._knowledge()['holders'][hb].values()
        assert list(claim) == [7] and claim[7]['outcome'] == 'ripe', "terminal outcome upgrades pending"
        sim._remember_trial(hb, dict(rec, outcome='frost'))
        assert claim[7]['outcome'] == 'ripe', "a terminal copy is never rewritten"


def test_retention_bounds_evict_oldest_first():
    with knowledge_on():
        sim = make_sim()
        holder = sim._holder_id(sim.colonies[0])
        for tid in range(40):                              # 40 observations of ONE claim
            sim._remember_trial(holder, {'id': tid, 'season': 0, 'oasis': False, 'cost': 5.0,
                                         'step': tid, 'origin': holder, 'outcome': 'ripe'})
        (claim,) = sim._knowledge()['holders'][holder].values()
        assert len(claim) == sandkings.KNOWLEDGE_MAX_EVIDENCE == 32
        assert min(claim) == 8 and max(claim) == 39, "ids 0-7 evicted oldest first"
        other = sim._holder_id(sim.colonies[1])
        for i in range(20):                                # 20 distinct claims for another holder
            sim._remember_trial(other, {'id': 100 + i, 'season': i % 4, 'oasis': i >= 4 or False,
                                        'cost': 5.0, 'step': i, 'origin': other, 'outcome': 'ripe'})
        claims = sim._knowledge()['holders'][other]
        assert len(claims) <= sandkings.KNOWLEDGE_MAX_CLAIMS == 16


def test_replaced_plot_closes_earlier_trial():
    with knowledge_on():
        sim = make_sim()
        colony = sim.colonies[0]
        plot, _ = sow(sim, colony)
        first = sim._knowledge()['pending'][plot][0]
        sim._register_trial(colony, plot, 5.0)             # replanted before any reconcile
        pending_id = sim._knowledge()['pending'][plot][0]
        assert pending_id != first
        (claim,) = sim._knowledge()['holders'][sim._holder_id(colony)].values()
        assert claim[first]['outcome'] == 'destroyed' and claim[pending_id]['outcome'] is None


def test_retired_holder_loses_claims_and_pending_but_copies_survive():
    with knowledge_on():
        sim = make_sim()
        a, b = sim.colonies[0], sim.colonies[1]
        plot, _ = sow(sim, a)
        rec = only_record(sim, a)
        hb = sim._holder_id(b)
        sim._remember_trial(hb, rec)                       # b holds a copy
        sim._deactivate_slot(a.colony_id)
        k = sim._knowledge()
        assert sim._holder_id(a) not in k['holders'] and plot not in k['pending']
        assert rec['id'] in next(iter(k['holders'][hb].values())), "copy held by the living colony survives"


def test_respawn_identity_change_discards_pending():
    with knowledge_on():
        sim = make_sim()
        colony = sim.colonies[0]
        plot, _ = sow(sim, colony)
        colony.founded_step += 1000                        # same slot, new founding identity
        sim._grow_crops()
        assert plot not in sim._knowledge()['pending'], "pending trial of a dead identity is discarded"


def test_old_checkpoint_without_state_runs_and_roundtrips():
    with knowledge_on():
        sim = make_sim()
        assert not hasattr(sim, '_colony_knowledge')
        sim._grow_crops()                                  # lazy: no crash, no allocation needed to run
        colony = sim.colonies[0]
        sow(sim, colony)
        clone = pickle.loads(pickle.dumps(sim))
        assert clone._knowledge()['holders'].keys() == sim._knowledge()['holders'].keys()
        del clone._colony_knowledge                        # an old save has no such attribute
        clone._grow_crops()
        assert clone._knowledge() == {'next_id': 0, 'pending': {}, 'holders': {}}


def deliver(sim, giver, recipient, refuse=False):
    """Dispatch a food tribute giver -> recipient and run diplomacy until the envoy is resolved."""
    giver.maw.food_stored = 400.0
    giver.genome.loyalty = 1.0                  # the tribute choice (benefit > cost) must not decline here
    mx, my, mz = giver.maw.position
    worker = SandKing(giver.colony_id, (mx + 1, my, mz), UnitType.WORKER)
    giver.units.append(worker)
    d = sim._diplomacy()
    d.rel(giver.colony_id, recipient.colony_id).last_gift_sent = -10 ** 6
    if refuse:
        d.war_target[recipient.colony_id] = giver.colony_id
    assert sim._dispatch_gift(giver, recipient.colony_id)
    rx, ry, rz = recipient.maw.position
    worker.position = (rx + 1, ry, rz)          # arrival is under test here, not terrain pathing
    for _ in range(600):
        sim._resolve_diplomacy()
        if worker.gift_to < 0:
            break
    assert worker.gift_to < 0, "envoy resolved"
    giver.units.remove(worker)


def claim_ids(sim, colony):
    out = set()
    for claim in sim._knowledge()['holders'].get(sim._holder_id(colony), {}).values():
        out.update(claim)
    return out


def test_accepted_gift_relays_newest_claim_with_original_ids():
    with knowledge_on():
        sim = make_sim()
        a, b = sim.colonies[0], sim.colonies[1]
        sow(sim, a)
        sent = only_record(sim, a)
        deliver(sim, a, b)
        assert claim_ids(sim, b) == {sent['id']}
        (claim,) = sim._knowledge()['holders'][sim._holder_id(b)].values()
        assert claim[sent['id']]['origin'] == sim._holder_id(a), "original evidence identity preserved"
        assert claim[sent['id']]['cost'] == sent['cost']


def test_refused_gift_relays_nothing():
    with knowledge_on():
        sim = make_sim()
        a, b = sim.colonies[0], sim.colonies[1]
        sow(sim, a)
        deliver(sim, a, b, refuse=True)
        assert claim_ids(sim, b) == set()
        assert sim._holder_id(b) not in sim._knowledge()['holders']


def test_repeated_relay_adds_no_duplicate_and_upgrades_pending():
    with knowledge_on():
        sim = make_sim()
        a, b = sim.colonies[0], sim.colonies[1]
        plot, _ = sow(sim, a)
        deliver(sim, a, b)
        (claim,) = sim._knowledge()['holders'][sim._holder_id(b)].values()
        (tid,) = claim
        assert claim[tid]['outcome'] is None, "b received the trial while still pending"
        sim._crops()[plot] = 10 ** 6
        sim._grow_crops()                                  # a observes ripening
        assert claim[tid]['outcome'] is None, "b learns nothing without a delivery"
        assert sim._share_claim(a, b) == 0, "same evidence id is not new"
        assert len(claim) == 1 and claim[tid]['outcome'] == 'ripe', "later relay upgrades pending"


def test_independent_observations_and_surviving_copy_after_origin_death():
    with knowledge_on():
        sim = make_sim(ncol=3)
        a, b, c = sim.colonies
        sow(sim, a)
        sow(sim, c, xy=(5, 5))
        deliver(sim, a, b)
        deliver(sim, c, b)
        ids_a, ids_c = claim_ids(sim, a), claim_ids(sim, c)
        assert len(ids_a) == len(ids_c) == 1 and not (ids_a & ids_c)
        assert claim_ids(sim, b) == ids_a | ids_c, "two independent observations, each counted once"
        sim._deactivate_slot(a.colony_id)
        assert claim_ids(sim, a) == set()
        assert claim_ids(sim, b) == ids_a | ids_c, "copy held by a living colony survives the origin's death"


def test_enabled_sim_steps_progress_without_error():
    with knowledge_on():
        sim = make_sim()
        sow(sim, sim.colonies[0])
        start = sim.step_count
        for _ in range(40):
            sim.step()                                      # ordinary enabled progression
        assert sim.step_count == start + 40


_RUNNER = None


def _runner():
    """run_tests.py loaded once as a module: its _reset_gates/_seed are the battery's isolation entry points."""
    global _RUNNER
    if _RUNNER is None:
        import importlib.util
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        spec = importlib.util.spec_from_file_location("run_tests_probe", os.path.join(root, "run_tests.py"))
        _RUNNER = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_RUNNER)
    return _RUNNER


ACCEPT_SEEDS = (71, 72, 73)
ACCEPT_STEPS = int(os.environ.get("KNOWLEDGE_ACCEPT_STEPS", "150"))   # TC-4 evidence used 600 and 1400


def run_seeded(seed: int, steps: int, gate: bool) -> dict:
    """One seeded run; returns a state digest plus the metrics TC-4 compares (gate restored afterwards)."""
    import hashlib
    import time
    before = sandkings.COLONY_KNOWLEDGE_ENABLED
    runner = _runner()
    runner._reset_gates()            # project isolation entry: gates, neat registry, tongue flags, caster threads
    sandkings.COLONY_KNOWLEDGE_ENABLED = gate
    try:
        runner._seed()               # random, numpy and torch, exactly as the battery seeds each suite
        random.seed(seed)
        np.random.seed(seed)
        sim = SandKingsSimulation(width=48, height=36, depth=12, num_colonies=3)
        sim.harsh = True
        t0 = time.perf_counter()
        for _ in range(steps):
            sim.step()
        elapsed = time.perf_counter() - t0
        h = hashlib.sha256()
        h.update(repr((sim.step_count, [(round(float(c.maw.food_stored), 6), len(c.units),
                                         sorted((u.position, int(u.health)) for u in c.units))
                                        for c in sim.colonies])).encode())
        h.update(repr(random.getstate()).encode())
        h.update(repr(np.random.get_state()[1].tolist()).encode())
        h.update(sim.world.voxels.tobytes())
        k = getattr(sim, '_colony_knowledge', None) or {'holders': {}}
        trials = [r for cl in k['holders'].values() for claim in cl.values() for r in claim.values()]
        recs = list((getattr(sim, '_colony_decisions', None) or {'records': []})['records'])
        return {
            'seed': seed, 'gate': gate, 'digest': h.hexdigest(), 'ms_per_step': 1000 * elapsed / steps,
            'food': round(sum(float(c.maw.food_stored) for c in sim.colonies), 1),
            'units': sum(len(c.units) for c in sim.colonies),
            'alive': sum(bool(c.is_alive()) for c in sim.colonies),
            'trial_ids': len({r['id'] for r in trials}),
            'trial_outcomes': {o: sum(1 for r in trials if r['outcome'] == o)
                               for o in ('ripe', 'frost', 'destroyed', None)},
            'decisions': {a: sum(1 for r in recs if r['action'] == a) for a in ('send', 'decline')},
            'decision_outcomes': {o: sum(1 for r in recs if r['outcome'] == o)
                                  for o in ('accepted', 'refused', 'lost', 'declined', None)},
            'sim': sim,
        }
    finally:
        sandkings.COLONY_KNOWLEDGE_ENABLED = before


def test_acceptance_gate_off_is_deterministic_and_allocates_nothing():
    a = run_seeded(ACCEPT_SEEDS[0], ACCEPT_STEPS, gate=False)
    b = run_seeded(ACCEPT_SEEDS[0], ACCEPT_STEPS, gate=False)
    assert a['digest'] == b['digest'], "same seed, gate off: identical state and RNG stream"
    assert not hasattr(a['sim'], '_colony_knowledge') and not hasattr(a['sim'], '_colony_decisions')


def test_acceptance_matched_three_seed_comparison_and_pickle_roundtrip():
    rows = []
    for seed in ACCEPT_SEEDS:
        off = run_seeded(seed, ACCEPT_STEPS, gate=False)
        on = run_seeded(seed, ACCEPT_STEPS, gate=True)
        rows.append((off, on))
        assert on['alive'] >= 1 and on['units'] >= 0 and on['food'] == on['food'], "no crash / NaN food"
        assert on['trial_ids'] <= sum(on['trial_outcomes'].values()) + 1
        k = on['sim']._knowledge()
        assert all(len(cl) <= sandkings.KNOWLEDGE_MAX_CLAIMS for cl in k['holders'].values())
        assert all(len(claim) <= sandkings.KNOWLEDGE_MAX_EVIDENCE
                   for cl in k['holders'].values() for claim in cl.values())
        assert len(on['sim']._decisions()['records']) <= 800
        # pickle round-trip then ordinary progression on the enabled sim
        before = sandkings.COLONY_KNOWLEDGE_ENABLED
        sandkings.COLONY_KNOWLEDGE_ENABLED = True
        try:
            clone = pickle.loads(pickle.dumps(on['sim']))
            start = clone.step_count
            for _ in range(20):
                clone.step()
            assert clone.step_count == start + 20
        finally:
            sandkings.COLONY_KNOWLEDGE_ENABLED = before
    if ACCEPT_STEPS >= 600:   # shorter runs may never reach an eligible gift
        sends = sum(on['decisions']['send'] for _, on in rows)
        assert sends >= 1, "gate on: at least one natural tribute must be sent across the seeds"
    lines = ["TC-4 matched comparison, steps=%d (gate off | on):" % ACCEPT_STEPS]
    for off, on in rows:
        lines.append(f" seed {off['seed']}: food {off['food']} | {on['food']}; units {off['units']} | {on['units']}; "
                     f"alive {off['alive']} | {on['alive']}; ms/step {off['ms_per_step']:.1f} | {on['ms_per_step']:.1f}; "
                     f"trials {on['trial_ids']} {on['trial_outcomes']}; decisions {on['decisions']} "
                     f"{on['decision_outcomes']}")
    scratch = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".tmp")
    os.makedirs(scratch, exist_ok=True)
    with open(os.path.join(scratch, "tc4_acceptance.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")


def test_runner_registers_and_resets_the_gate():
    runner = _runner()
    assert "COLONY_KNOWLEDGE_ENABLED" in runner._GATE_NAMES
    assert runner._GATE_DEFAULTS["COLONY_KNOWLEDGE_ENABLED"] is False
    sandkings.COLONY_KNOWLEDGE_ENABLED = True               # a suite leaks the gate on ...
    runner._reset_gates()                                    # ... and the runner restores it between suites
    assert sandkings.COLONY_KNOWLEDGE_ENABLED is False


def test_gate_off_allocates_nothing():
    sim = make_sim()
    assert sandkings.COLONY_KNOWLEDGE_ENABLED is False
    colony = sim.colonies[0]
    sow(sim, colony)
    sim._grow_crops()
    assert not hasattr(sim, '_colony_knowledge')
