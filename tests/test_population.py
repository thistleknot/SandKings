"""Acceptance tests for SPEC_POPULATION.md (POP-1..POP-6) - the scrub choke point + its checklist guard.

Phase 0 is inert: with dynamic_population=False (the default), the sim must be
byte-identical to pre-Phase-0. The new fields and method are defined but unwired.

Test clauses:
- POP-1 (GATING): identity; legacy respawn contract holds; no RNG draws; 45-suite stays green
- POP-2: pop_state defaults POP_ACTIVE, getattr-guarded, pickles
- POP-3: scrub choke point (_deactivate_slot); ≥3 varied pre-states; clears all stale state except house_grudges
- POP-4: MAX_COLONIES constant exists; construction with num_colonies ∈ {2,4,8}
- POP-5: scrub covers the 6 specs shipped since Phase 0 (suzerain/repression/wages/domestication/madness/refugee)
- POP-6: checklist-enforcement guard — a new per-colony field with no scrub row/PRESERVE entry fails this test
"""

import os
import pickle
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "sim"))

import numpy as np

from sandkings import (
    RESPAWN_DELAY,
    RESPAWN_FOOD,
    MAX_COLONIES,
    DYNAMIC_POPULATION,
    POP_ACTIVE,
    POP_DORMANT,
    POP_SUCCESSION,
    SPARTAN_LOYALTY,
    SUCCESSION_WINDOW,
    CAPTURE_HEALTH,
    SLOT_SCRUB_SURFACES,
    SLOT_SCRUB_PRESERVE,
    Beast,
    Colony,
    ColonyGenome,
    SandKing,
    SandKingsSimulation,
    UnitType,
    VoxelType,
)


def make_sim(seed: int = 11, num_colonies: int = 3, **kwargs) -> SandKingsSimulation:
    """Make a fresh sim with optional seed/num_colonies override (mirroring test_terrarium.py)."""
    random.seed(seed)
    np.random.seed(seed)
    return SandKingsSimulation(width=40, height=30, depth=12, num_colonies=num_colonies, **kwargs)


# ============================================================================
# POP-1: IDENTITY (§4). Load-bearing.
# ============================================================================

def test_pop1_identity_flag_default_off():
    """dynamic_population flag defaults to False."""
    sim = make_sim()
    assert getattr(sim, 'dynamic_population', None) is False
    assert sim.dynamic_population == DYNAMIC_POPULATION
    assert DYNAMIC_POPULATION is False


def test_pop1_identity_legacy_respawn_contract():
    """Legacy respawn contract still holds: death→pending→respawn.

    Mirrors test_terrarium.py::test_maw_death_cascade_and_respawn.
    This is the load-bearing identity test: the full chain must work
    exactly as before Phase 0.
    """
    sim = make_sim()
    victim = sim.colonies[2]
    victim_id = victim.colony_id

    # Kill the maw
    victim.maw.take_damage(500 + 1)
    assert not victim.maw.alive

    # Check death cascade
    sim._check_maw_deaths()
    assert victim_id in sim.pending_respawns
    assert sim.pending_respawns[victim_id] == sim.step_count + RESPAWN_DELAY
    assert not victim.units, "fallen colony's units become corpses"
    assert not (sim.world.ownership == victim_id).any(), "ownership cleared"
    assert not sim.pheromones.trails[:, :, :, victim_id, :].any(), "pheromones zeroed"

    # Not due yet
    sim._process_respawns()
    assert not sim.colonies[2].is_alive()

    # Fast-forward and respawn
    sim.step_count += RESPAWN_DELAY
    sim._process_respawns()
    arrival = sim.colonies[2]
    assert arrival.is_alive()
    assert arrival.colony_id == victim_id, "slot keeps its id (color + pheromone channel)"
    assert arrival.maw.food_stored <= RESPAWN_FOOD
    assert len(arrival.units) == 3
    assert victim_id not in sim.pending_respawns


# ============================================================================
# POP-2: pop_state field (§2.3, §3.3).
# ============================================================================

def test_pop2_pop_state_defaults_active():
    """Fresh colony: pop_state == POP_ACTIVE."""
    sim = make_sim()
    for colony in sim.colonies:
        assert colony.pop_state == POP_ACTIVE


def test_pop2_pop_state_getattr_guarded_on_bare_instance():
    """Getattr guard: old/bare objects safely default to POP_ACTIVE."""
    # Create a bare instance without pop_state
    colony = object.__new__(Colony)
    colony.colony_id = 0

    # Guard on read
    assert getattr(colony, 'pop_state', POP_ACTIVE) == POP_ACTIVE

    # After normalization in a sim context (one step() call), it's there
    sim = make_sim()
    # Manually strip pop_state to simulate an old save
    for c in sim.colonies:
        if hasattr(c, 'pop_state'):
            del c.pop_state

    # One step normalizes it
    sim.step_count = 0  # reset to avoid skip logic
    old_count = sim.step_count
    sim.step()

    # Normalized
    for c in sim.colonies:
        assert hasattr(c, 'pop_state')
        assert c.pop_state == POP_ACTIVE


def test_pop2_pop_state_pickle_roundtrip():
    """Pickle round-trip preserves pop_state."""
    sim = make_sim()
    colony = sim.colonies[0]
    pickled = pickle.dumps(colony)
    restored = pickle.loads(pickled)
    assert restored.pop_state == POP_ACTIVE


# ============================================================================
# POP-3: Scrub choke point (§2.4, §3.1, §3.2). Permutation battery.
# ============================================================================

def test_pop3_scrub_p1_politics_and_ownership():
    """P1: politics + ownership scrub clean.

    Set inbound & outbound relations, a truce, an ally latch, a war target
    both directions, and paint ownership voxels. After scrub: all gone.
    """
    sim = make_sim()
    target_cid = 1
    other_cid = 0
    target_colony = sim.colonies[target_cid]

    # Paint ownership
    sim.world.ownership[5:10, 5:10, 5:8] = target_cid
    assert (sim.world.ownership == target_cid).any()

    # Set up politics: both directions. Real API (politics.Diplomacy):
    # relations keyed by (a,b) tuple -> Relation object; truce_until/allied
    # keyed by frozenset; war_target/last_betrayal keyed by int.
    d = sim._diplomacy()
    d.rel(other_cid, target_cid).adjust(50)   # outbound
    d.rel(target_cid, other_cid).adjust(30)   # inbound
    d.truce_until[frozenset((other_cid, target_cid))] = 1000
    d.allied[frozenset((other_cid, target_cid))] = True
    d.war_target[target_cid] = other_cid
    d.war_target[other_cid] = target_cid
    d.last_betrayal[target_cid] = 500

    # Verify setup
    assert (target_cid, other_cid) in d.relations or (other_cid, target_cid) in d.relations
    assert frozenset((other_cid, target_cid)) in d.truce_until
    assert frozenset((other_cid, target_cid)) in d.allied
    assert d.war_target.get(target_cid) == other_cid or d.war_target.get(other_cid) == target_cid
    assert d.last_betrayal.get(target_cid) == 500

    # Scrub
    sim._deactivate_slot(target_cid)

    # Assert clean
    assert target_colony.pop_state == POP_DORMANT
    assert not (sim.world.ownership == target_cid).any()
    for (a, b) in d.relations.keys():
        assert a != target_cid and b != target_cid
    for key in d.truce_until.keys():
        assert target_cid not in key
    for key in d.allied.keys():
        assert target_cid not in key
    assert d.war_target.get(target_cid) is None
    assert d.last_betrayal.get(target_cid) is None


def test_pop3_scrub_p2_thralls_gifts_pheromones():
    """P2: thralls + gifts + pheromones scrub clean.

    Make units in another colony laboring_for or gift_to the target.
    Deposit pheromones. After scrub: all gone.
    """
    sim = make_sim()
    target_cid = 1
    captor_colony = sim.colonies[target_cid]
    other_cid = 0
    other_colony = sim.colonies[other_cid]

    # Create thralls in other colony laboring for target
    thrall1 = SandKing(other_cid, (5, 5, 5), UnitType.WORKER)
    thrall1.laboring_for = target_cid
    thrall1.defiance = 0.5
    other_colony.units.append(thrall1)

    thrall2 = SandKing(other_cid, (6, 6, 6), UnitType.WORKER)
    thrall2.laboring_for = target_cid
    thrall2.defiance = 0.3
    other_colony.units.append(thrall2)

    # Create gift unit
    gift_unit = SandKing(other_cid, (7, 7, 7), UnitType.WORKER)
    gift_unit.gift_to = target_cid
    other_colony.units.append(gift_unit)

    # Deposit pheromones on target's channel
    sim.pheromones.trails[10:15, 10:15, 5:8, target_cid, 0] = 1.0
    assert sim.pheromones.trails[:, :, :, target_cid, :].any()

    # Scrub
    sim._deactivate_slot(target_cid)

    # Assert clean
    assert captor_colony.pop_state == POP_DORMANT
    for other in sim.colonies:
        if other.colony_id == target_cid:
            continue
        for unit in other.units:
            assert getattr(unit, 'laboring_for', -1) != target_cid
            assert getattr(unit, 'gift_to', -1) != target_cid
            # a released thrall's defiance is reset; units that were never
            # thralls may not carry the attribute at all (getattr-guarded)
            assert getattr(unit, 'defiance', 0.0) == 0.0
    assert not sim.pheromones.trails[:, :, :, target_cid, :].any()


def test_pop3_scrub_p3_disposition_monitors_learners_pending():
    """P3: disposition + monitors/learners + pending scrub clean.

    Set disposition off-neutral; touch monitors/learners; schedule pending respawn.
    After scrub: all reset/cleared.
    """
    sim = make_sim()
    target_cid = 1
    target_colony = sim.colonies[target_cid]

    # Set disposition off-neutral
    target_colony.favoritism = 0.8
    target_colony.agitation = 0.5
    target_colony.confidence = 0.2

    # Add to monitors and learners. `monitors` is ctor-initialized; `learners`
    # is created lazily on first neural use, so ensure it exists for the test.
    if not hasattr(sim, 'learners'):
        sim.learners = {}
    sim.monitors[target_cid] = "mock_monitor"
    sim.learners[target_cid] = "mock_learner"

    # Schedule a pending respawn
    sim.pending_respawns[target_cid] = sim.step_count + 100

    # Verify setup
    assert target_colony.favoritism != 0.0
    assert target_colony.agitation != 0.0
    assert target_colony.confidence != 0.5
    assert target_cid in sim.monitors
    assert target_cid in sim.learners
    assert target_cid in sim.pending_respawns

    # Scrub
    sim._deactivate_slot(target_cid)

    # Assert clean
    assert target_colony.pop_state == POP_DORMANT
    assert target_colony.favoritism == 0.0
    assert target_colony.agitation == 0.0
    assert target_colony.confidence == 0.5
    assert target_cid not in sim.monitors
    assert target_cid not in sim.learners
    assert target_cid not in sim.pending_respawns


def test_pop3_scrub_out_of_scope_house_grudges_intact():
    """Out-of-scope guard: house_grudges (keyed by NAME, not colony_id) survive.

    Slot scrub must not erase lineage grudges (they are dynasty property,
    not slot property).
    """
    sim = make_sim()
    target_cid = 1

    # Seed a house_grudges entry by house NAME (not colony_id)
    if not hasattr(sim, 'house_grudges'):
        sim.house_grudges = {}
    house_name = "House Crimson"
    sim.house_grudges[house_name] = 0.8  # grudge against the house lineage

    # Scrub the slot
    sim._deactivate_slot(target_cid)

    # Assert house_grudges by name is INTACT
    assert house_name in sim.house_grudges
    assert sim.house_grudges[house_name] == 0.8


# ============================================================================
# POP-4: MAX_COLONIES constant (§2.1).
# ============================================================================

def test_pop4_max_colonies_constant():
    """MAX_COLONIES == 8."""
    assert MAX_COLONIES == 8


def test_pop4_construction_num_colonies_2():
    """Construction with num_colonies=2 succeeds."""
    random.seed(42)
    np.random.seed(42)
    sim = SandKingsSimulation(width=40, height=30, depth=12, num_colonies=2)
    assert len(sim.colonies) == 2
    assert sim.pheromones.trails.shape[3] == 2
    assert sim.num_colonies <= MAX_COLONIES


def test_pop4_construction_num_colonies_4():
    """Construction with num_colonies=4 succeeds."""
    random.seed(43)
    np.random.seed(43)
    sim = SandKingsSimulation(width=40, height=30, depth=12, num_colonies=4)
    assert len(sim.colonies) == 4
    assert sim.pheromones.trails.shape[3] == 4
    assert sim.num_colonies <= MAX_COLONIES


def test_pop4_construction_num_colonies_8():
    """Construction with num_colonies=8 succeeds."""
    random.seed(44)
    np.random.seed(44)
    sim = SandKingsSimulation(width=40, height=30, depth=12, num_colonies=8)
    assert len(sim.colonies) == 8
    assert sim.pheromones.trails.shape[3] == 8
    assert sim.num_colonies <= MAX_COLONIES


# ============================================================================
# POP-5: scrub covers the 6 specs shipped since Phase 0 (§3.1 rows 15-23).
# ============================================================================

def test_pop5_scrub_p4_suzerain_repression_wages_beasts_madness_refugee():
    """P4: suzerain + repression + wages + domestication + madness + refugee scrub clean.

    A different target/colony-count/magnitudes than P1-P3 (fixtures teach the
    rule, not the instance). Negative controls confirm the scrub is
    slot-local, not global.
    """
    sim = make_sim(seed=23, num_colonies=4)
    target_cid = 2
    target = sim.colonies[target_cid]
    vassal_cid = 0          # a colony target holds as vassal
    bystander_cid = 1       # untouched — negative control
    overlord_cid = 3        # a colony that holds target as ITS vassal
    vassal = sim.colonies[vassal_cid]
    bystander = sim.colonies[bystander_cid]
    overlord = sim.colonies[overlord_cid]

    # --- suzerain: target holds a vassal AND is itself a vassal of another house
    target.overlord_of = {vassal_cid}
    target.overlord_grudge = 0.4
    vassal.tributary_to = target_cid
    vassal.overlord_grudge = 0.6
    target.tributary_to = overlord_cid
    overlord.overlord_of = {target_cid, bystander_cid}   # bystander stays a vassal of overlord
    epoch_before = getattr(sim, '_suzerain_epoch', 0)

    # --- repression
    target.subjugation_memory = 0.7
    bystander.subjugation_memory = 0.9   # negative control: must survive

    # --- wages: target as buyer (with a bound laborer) and as seller
    laborer = SandKing(vassal_cid, (2, 2, 2), UnitType.WORKER)
    laborer.laboring_for = target_cid
    laborer.wage_ratio = 0.5
    vassal.units.append(laborer)
    contracts = sim._wage_contracts()
    contracts.append({'kind': 'labor', 'factor': None, 'buyer_id': target_cid,
                       'seller_id': vassal_cid, 'unit_ids': [laborer.unit_id],
                       'escrow': 12.0, 'alive': True, 'suspended': False, 'w': 0.5,
                       'last_reneg': 0})
    contracts.append({'kind': 'labor', 'factor': None, 'buyer_id': bystander_cid,
                       'seller_id': target_cid, 'unit_ids': [], 'escrow': 5.0,
                       'alive': True, 'suspended': False, 'w': 0.5, 'last_reneg': 0})
    bystander_currency_before = getattr(bystander, 'currency', 0.0)

    # --- domestication: two beasts, one owned by target, one by bystander (negative control)
    beast_owned = Beast(species='beetle', position=(3, 3, 3), health=10, attack=1,
                         hunt_range=0, bounty=1)
    beast_owned.owner = target_cid
    beast_owned._starve = 2
    beast_other = Beast(species='beetle', position=(4, 4, 4), health=10, attack=1,
                         hunt_range=0, bounty=1)
    beast_other.owner = bystander_cid
    fauna = sim._fauna()
    fauna.append(beast_owned)
    fauna.append(beast_other)

    # --- madness / refugee
    target.madness = 0.55
    target.mad = True
    target.refugee_until = sim.step_count + 200

    # Scrub
    sim._deactivate_slot(target_cid)

    # --- suzerain assertions
    assert target.overlord_of == set()
    assert target.overlord_grudge == 0.0
    assert target.tributary_to == -1
    assert vassal.tributary_to == -1, "reciprocal: freed from target's vassalage"
    assert vassal.overlord_grudge == 0.0
    assert target_cid not in overlord.overlord_of, "reciprocal: target dropped from its overlord's set"
    assert bystander_cid in overlord.overlord_of, "negative control: bystander's vassalage untouched"
    assert getattr(sim, '_suzerain_epoch', 0) > epoch_before

    # --- repression assertions
    assert target.subjugation_memory == 0.0
    assert bystander.subjugation_memory == 0.9, "negative control: bystander's memory untouched"

    # --- wages assertions
    for c in sim._wage_contracts():
        assert not (c['alive'] and (c['buyer_id'] == target_cid or c['seller_id'] == target_cid))
    assert getattr(laborer, 'laboring_for', -1) == -1
    assert getattr(laborer, 'wage_ratio', None) == 0.0
    assert getattr(bystander, 'currency', 0.0) == bystander_currency_before + 5.0, (
        "bystander was the buyer on the OTHER contract (target as seller) -- closing that contract "
        "refunds ITS escrow to the surviving buyer too, regardless of which side cid was on")

    # --- domestication assertions
    assert beast_owned.owner == -1
    assert beast_owned._starve == 0
    assert beast_other.owner == bystander_cid, "negative control: untouched"

    # --- madness / refugee assertions
    assert target.madness == 0.0
    assert target.mad is False
    assert target.refugee_until == 0

    # --- liveness
    assert not target.is_alive()
    assert target.pop_state == POP_DORMANT


# ============================================================================
# POP-6: checklist-enforcement guard (§3.1.1) — a new per-colony field with no
# scrub row/PRESERVE entry fails this test.
# ============================================================================

def test_pop6_scrub_inventory_is_complete():
    """Every non-preserved per-colony field must return to a fresh-placeholder
    (or registry-declared) value after _deactivate_slot. Dirties every such
    field, scrubs, and diffs against a fresh Colony baseline / the registry's
    declared cleared_value.

    Known limitation (stated, not papered over): this only auto-detects
    fields present on colony.__dict__ at dirty-time (i.e. already created,
    eagerly or lazily). A brand-new lazily-created field that no fixture in
    this test happens to instantiate is caught only via its own
    SLOT_SCRUB_SURFACES row (see the stamp loop below), not by the generic
    diff. The spec rule (§3.1.1) is the actual enforcement; this test is the
    mechanical half of it.
    """
    sim = make_sim(seed=29, num_colonies=3)
    target_cid = 1
    colony = sim.colonies[target_cid]
    baseline = Colony(target_cid, colony.maw.position, ColonyGenome())

    # Stamp every colony-target registry row with a non-default value first,
    # so lazily-created fields (not yet on __dict__) are covered too.
    registry_by_field = {row[2]: row for row in SLOT_SCRUB_SURFACES
                          if row[1] == 'colony' and row[2] is not None
                          and row[2] not in ('units', 'territory')}
    for field, row in registry_by_field.items():
        cleared = row[3]
        if isinstance(cleared, bool):
            setattr(colony, field, not cleared)
        elif isinstance(cleared, (int, float)) and not isinstance(cleared, bool):
            setattr(colony, field, cleared + 7 if field != 'tributary_to' else 5)
        elif isinstance(cleared, frozenset) or field == 'overlord_of':
            setattr(colony, field, {99})
        else:
            setattr(colony, field, cleared)

    # Generically dirty every already-materialized, non-preserved attribute.
    dirtied = []
    for name, value in list(vars(colony).items()):
        if name in SLOT_SCRUB_PRESERVE or name == 'units':
            continue
        if isinstance(value, bool):
            setattr(colony, name, not value); dirtied.append(name)
        elif isinstance(value, int) and not isinstance(value, bool):
            setattr(colony, name, value + 7); dirtied.append(name)
        elif isinstance(value, float):
            setattr(colony, name, value + 0.37); dirtied.append(name)
        elif isinstance(value, str):
            setattr(colony, name, "DIRTY"); dirtied.append(name)
        elif isinstance(value, set):
            setattr(colony, name, {99}); dirtied.append(name)
        elif isinstance(value, dict):
            setattr(colony, name, {'dirty': 1}); dirtied.append(name)
        # lists and anything else: skip (units handled by row 12 separately)

    sim._deactivate_slot(target_cid)

    for name in dirtied:
        if name in registry_by_field:
            expected = registry_by_field[name][3]
        else:
            expected = getattr(baseline, name, None)
        actual = getattr(colony, name)
        assert actual == expected, (
            f"per-colony field '{name}' survives _deactivate_slot (got {actual!r}, expected {expected!r}) "
            f"-- add a row to SLOT_SCRUB_SURFACES + a scrub op in _deactivate_slot, or classify it in "
            f"SLOT_SCRUB_PRESERVE with a rationale in SPEC_POPULATION.md §3.1"
        )

    # Registry integrity: every colony-target row's field is actually at its
    # declared cleared_value post-scrub (catches a declared-but-unimplemented row).
    for field, row in registry_by_field.items():
        assert getattr(colony, field) == row[3], (
            f"SLOT_SCRUB_SURFACES declares '{field}' cleared to {row[3]!r} but _deactivate_slot leaves "
            f"{getattr(colony, field)!r}"
        )


def test_pop6_brains_and_lazy_surfaces_scrubbed():
    """POP-6: lazily created MAW/DF/sim surfaces must scrub cleanly on slot deactivation."""
    import sandkings as sk
    prev_maw = sk.BRAINS_MAW_ENABLED
    prev_ws = sk.BRAINS_WORKSHOPS_ENABLED
    sk.BRAINS_MAW_ENABLED = True
    sk.BRAINS_WORKSHOPS_ENABLED = True
    try:
        sim = make_sim(seed=37, num_colonies=3)
        for _ in range(30):
            sim.step()
        target_cid = 1
        sim._deactivate_slot(target_cid)
        col = sim.colonies[target_cid]
        assert col.maw_brain_state is None
        assert col.maw_desires is None
        assert col.terrain_jobs is None
        assert col.labor_assignments is None
        assert col.brood_organs is None
        sub_nets = getattr(sim, '_spawn_subnetworks', None)
        assert not (isinstance(sub_nets, dict) and target_cid in sub_nets)
        work_p = getattr(sim, 'work_pheromones', None)
        if work_p is not None and target_cid < work_p.shape[3]:
            assert not work_p[:, :, :, target_cid].any()
    finally:
        sk.BRAINS_MAW_ENABLED = prev_maw
        sk.BRAINS_WORKSHOPS_ENABLED = prev_ws


# ============================================================================
# POP-13: succession ENTRY is no longer loyalty-gated (§4 revision, NEW
# acceptance criterion — not to be confused with POP-9's budding-band test,
# which is unrelated and separately outlined in §7) — any fallen house with a
# surviving free unit gets a proto-queen attempt, regardless of genome.loyalty.
# Battery varies loyalty value, aspirant unit type, and free-unit count.
# ============================================================================

def _kill_maw(colony):
    colony.maw.alive = False


def test_pop13_low_loyalty_house_still_gets_succession_attempt():
    for seed, loyalty, unit_type, extra_free in (
        (41, 0.0, UnitType.WORKER, 0),
        (42, 0.35, UnitType.SOLDIER, 1),
        (43, 0.69, UnitType.WORKER, 2),   # just under SPARTAN_LOYALTY
    ):
        sim = make_sim(seed=seed, num_colonies=3, dynamic_population=True)
        cid = 1
        colony = sim.colonies[cid]
        assert loyalty < SPARTAN_LOYALTY
        colony.genome.loyalty = loyalty
        _kill_maw(colony)
        colony.units = [SandKing(cid, colony.maw.position, unit_type)]
        for i in range(extra_free):
            colony.units.append(SandKing(cid, colony.maw.position, UnitType.WORKER))

        sim._check_maw_deaths()

        assert colony.pop_state == POP_SUCCESSION, (
            f"seed={seed}: low-loyalty house ({loyalty}) did not enter succession — "
            f"the entry gate is still loyalty-restricted"
        )
        assert cid not in sim.pending_respawns


# ============================================================================
# POP-10: succession HAPPY PATH — the aspirant survives to the window's end
# and molts into a maw, the SAME house restored with SPARTAN_BOOST applied.
# Battery varies starting loyalty/brain_hidden across 3 cases.
# ============================================================================

def test_pop10_succession_happy_path_molts_and_restores_house():
    for seed, start_loyalty, start_brain in (
        (51, 0.2, 8),
        (52, 0.7, 10),
        (53, 0.95, 6),
    ):
        sim = make_sim(seed=seed, num_colonies=3, dynamic_population=True)
        cid = 1
        colony = sim.colonies[cid]
        colony.genome.loyalty = start_loyalty
        colony.genome.brain_hidden = start_brain
        _kill_maw(colony)
        aspirant = SandKing(cid, colony.maw.position, UnitType.SOLDIER)
        aspirant.is_aspirant = True
        colony.pop_state = POP_SUCCESSION
        colony.succession_until = sim.step_count  # window already elapsed
        colony.units = [aspirant]

        sim._succession_tick()

        assert colony.pop_state == POP_ACTIVE, f"seed={seed}: molt did not restore ACTIVE state"
        assert colony.maw.alive
        assert aspirant not in colony.units
        assert colony.genome.loyalty > start_loyalty, "SPARTAN_BOOST must raise loyalty on a successful molt"
        assert cid not in sim.pending_respawns


# ============================================================================
# POP-11: succession FAILURE (§4/§7 revision) — the heir falls during the
# window. No pending_respawns entry (no guaranteed replacement). Slot goes
# permanently POP_DORMANT via _deactivate_slot. Surviving caste (honor guard)
# is subjugated by a living rival (war target preferred, else nearest living
# colony) rather than corpsed. Battery: with-war-target, no-war-target
# (nearest-living fallback), and no-living-rival-at-all (corpse fallback).
# ============================================================================

def test_pop11_fail_succession_prefers_war_target_as_captor():
    sim = make_sim(seed=61, num_colonies=3, dynamic_population=True)
    cid, rival_cid, other_cid = 1, 0, 2
    colony = sim.colonies[cid]
    rival = sim.colonies[rival_cid]
    _kill_maw(colony)
    colony.pop_state = POP_SUCCESSION
    colony.succession_until = sim.step_count
    guard1 = SandKing(cid, colony.maw.position, UnitType.WORKER)
    guard2 = SandKing(cid, colony.maw.position, UnitType.SOLDIER)
    colony.units = [guard1, guard2]   # no aspirant present -> the heir fell
    sim._diplomacy().war_target[cid] = rival_cid

    sim._succession_tick()

    assert colony.pop_state == POP_DORMANT
    assert cid not in sim.pending_respawns
    for guard in (guard1, guard2):
        assert guard in rival.units
        assert guard not in colony.units
        assert guard.colony_id == rival_cid
        assert guard.laboring_for == -1
        assert guard.health == CAPTURE_HEALTH
        assert guard.defiance == 0.0


def test_pop11_fail_succession_falls_back_to_nearest_living_when_no_war_target():
    sim = make_sim(seed=62, num_colonies=3, dynamic_population=True)
    cid, other_cid = 1, 2
    colony = sim.colonies[cid]
    nearest = sim.colonies[other_cid]
    assert nearest.is_alive()
    _kill_maw(colony)
    colony.pop_state = POP_SUCCESSION
    colony.succession_until = sim.step_count
    guard = SandKing(cid, colony.maw.position, UnitType.WORKER)
    colony.units = [guard]
    # no war_target set for cid -> must fall back to _disposition_nearest

    sim._succession_tick()

    assert colony.pop_state == POP_DORMANT
    assert cid not in sim.pending_respawns
    assert guard.colony_id != cid
    captor = sim._colony_by_id(guard.colony_id)
    assert captor is not None and captor.is_alive()
    assert guard in captor.units
    assert guard.health == CAPTURE_HEALTH
    assert guard.defiance == 0.0


def test_pop11_fail_succession_corpses_survivors_when_no_living_rival_exists():
    sim = make_sim(seed=63, num_colonies=3, dynamic_population=True)
    cid = 1
    colony = sim.colonies[cid]
    _kill_maw(colony)
    colony.pop_state = POP_SUCCESSION
    colony.succession_until = sim.step_count
    guard = SandKing(cid, colony.maw.position, UnitType.WORKER)
    colony.units = [guard]
    # extinguish every other colony so no living rival exists to subjugate to
    for other in sim.colonies:
        if other.colony_id == cid:
            continue
        other.maw.alive = False
        other.pop_state = POP_DORMANT

    sim._succession_tick()

    assert colony.pop_state == POP_DORMANT
    assert cid not in sim.pending_respawns
    assert guard not in colony.units
    for other in sim.colonies:
        if other.colony_id != cid:
            assert guard not in other.units


# ============================================================================
# POP-12: death-loop-skip regression — a colony mid-succession-window must
# NOT be re-processed by the ordinary death cascade (corpse + pending_respawns)
# on every subsequent step; _check_maw_deaths must keep skipping it until the
# window resolves. Battery: check across several consecutive steps and with
# a second, unrelated dead colony present to prove only the succession slot
# is skipped, not maw-death handling generally.
# ============================================================================

def test_pop12_succession_window_is_skipped_by_ordinary_death_cascade():
    sim = make_sim(seed=71, num_colonies=3, dynamic_population=True)
    cid = 1
    colony = sim.colonies[cid]
    _kill_maw(colony)
    colony.pop_state = POP_SUCCESSION
    colony.succession_until = sim.step_count + SUCCESSION_WINDOW  # window still open
    aspirant = SandKing(cid, colony.maw.position, UnitType.SOLDIER)
    aspirant.is_aspirant = True
    colony.units = [aspirant]

    for step in range(3):
        sim.step_count += 1
        sim._check_maw_deaths()
        assert colony.pop_state == POP_SUCCESSION, (
            f"step {step}: succession window was clobbered by the ordinary death cascade"
        )
        assert cid not in sim.pending_respawns
        assert aspirant in colony.units, f"step {step}: aspirant was corpsed by the death cascade"
