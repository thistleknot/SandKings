"""MAW working memory, motif transfer and mutation polarity (REQ-034..036, UC-107)."""
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "sim"))

import numpy as np  # noqa: E402

import sandkings  # noqa: E402
from working_memory import WorkingMemory  # noqa: E402

GATES = ("BRAINS_MAW_ENABLED", "MAW_WORKING_MEMORY_ENABLED", "MAW_MOTIF_ENABLED", "MAW_POLARITY_ENABLED")


def _sim(seed=71):
    random.seed(seed)
    np.random.seed(seed)
    return sandkings.SandKingsSimulation(width=48, height=36, depth=12, num_colonies=3)


def _settle(memory, ticks=30):
    for _ in range(ticks):
        memory.step()


def test_memory_holds_cue_ignores_one_opposing_pulse_and_yields_to_a_sustained_one():
    memory = WorkingMemory()
    assert memory.read() is None
    memory.step("A")
    _settle(memory)
    assert memory.read() == "A"
    memory.step("B")
    _settle(memory)
    assert memory.read() == "A", "a single blip does not replace the held cue"
    for _ in range(10):
        memory.step("B")
    _settle(memory)
    assert memory.read() == "B"


def test_cue_tick_reads_hostiles_then_food_gain():
    sim = _sim()
    for c in sim.colonies:
        c.units.clear()
    colony = sim.colonies[0]
    sim._maw_memory_tick()
    assert colony.maw_working_memory.read() is None
    for _ in range(10):
        colony.maw.food_stored += 5.0
        sim._maw_memory_tick()
    assert colony.maw_working_memory.read() == "B"
    mx, my, mz = colony.maw.position
    enemy = sandkings.SandKing(sim.colonies[1].colony_id, (mx + 1, my, mz), sandkings.UnitType.SOLDIER)
    sim.colonies[1].units.append(enemy)
    for _ in range(20):
        sim._maw_memory_tick()
    assert colony.maw_working_memory.read() == "A"


def test_motif_blends_halfway_only_when_comprehended():
    sim = _sim()
    sender, recipient = sim.colonies[0], sim.colonies[1]
    import labor_optimizer as lo
    for colony, value in ((sender, 3.0), (recipient, 1.0)):
        colony.maw_desires = lo.MawDesires(colony_id=colony.colony_id)
        colony.maw_desires.labor_bias[:] = value
    recipient.genome.plasticity = 0.0
    sim._share_motif(sender, recipient)
    assert float(recipient.maw_desires.labor_bias[0]) == 1.0
    recipient.genome.plasticity = 1.0
    sim._share_motif(sender, recipient)
    assert float(recipient.maw_desires.labor_bias[0]) == 2.0


def test_polarity_calms_on_improvement_and_climbs_to_a_cap_on_stagnation():
    sim = _sim()
    assert abs(sim._polarity_rate(0.15, 500) - 0.105) < 1e-9
    rates = [sim._polarity_rate(0.15, 100) for _ in range(5)]
    assert [round(r, 4) for r in rates] == [0.1875, 0.225, 0.2625, 0.3, 0.3]
    assert sim._polarity_rate(0.9, 100) == 0.40


def test_enabled_run_allocates_memory_and_gates_off_allocate_nothing():
    before = {g: getattr(sandkings, g) for g in GATES}
    try:
        for gate in GATES:
            setattr(sandkings, gate, False)
        off = _sim()
        for _ in range(30):
            off.step()
        assert all(c.maw_working_memory is None for c in off.colonies) and not hasattr(off, "_maw_polarity")
        for gate in GATES:
            setattr(sandkings, gate, True)
        on = _sim()
        for _ in range(60):
            on.step()
        assert any(c.maw_working_memory is not None for c in on.colonies)
    finally:
        for gate, value in before.items():
            setattr(sandkings, gate, value)


def _clear_food(sim, position):
    """Remove anything a worker at this position would grab before it can be recalled."""
    v = sandkings.VoxelType
    for n in sim.world.get_neighbors_3d(position, radius=2):
        if sim.world.get_voxel(*n) in (v.FOOD, v.CORPSE, v.SHRUB_RIPE, v.CROP_RIPE):
            sim.world.set_voxel(*n, v.AIR)


def test_held_hostile_cue_walks_a_stray_worker_home_only_when_enabled():
    before = {g: getattr(sandkings, g) for g in GATES}
    try:
        steps = {}
        for enabled in (True, False):
            sandkings.BRAINS_MAW_ENABLED = sandkings.MAW_WORKING_MEMORY_ENABLED = enabled
            sim = _sim()
            colony = sim.colonies[0]
            mx, my, mz = colony.maw.position
            far = (mx + 12 if mx < 24 else mx - 12, my, mz)
            worker = sandkings.SandKing(colony.colony_id, far, sandkings.UnitType.WORKER)
            colony.units[:] = [worker]
            _clear_food(sim, far)
            colony.maw_working_memory = WorkingMemory()
            colony.maw_working_memory.step("A")
            _settle(colony.maw_working_memory)
            called = []
            sim._step_toward = lambda unit, target, col: called.append(target) or True
            sim._execute_unit_ai(worker, colony)
            steps[enabled] = colony.maw.position in called
        assert steps == {True: True, False: False}
    finally:
        for gate, value in before.items():
            setattr(sandkings, gate, value)


def test_spawn_memory_is_per_worker_and_recalls_only_the_one_that_saw_the_enemy():
    before = sandkings.SPAWN_WORKING_MEMORY_ENABLED
    try:
        sim = _sim()
        for c in sim.colonies:
            c.units.clear()
        colony = sim.colonies[0]
        mx, my, mz = colony.maw.position
        far = mx + 15 if mx < 24 else mx - 15
        saw = sandkings.SandKing(colony.colony_id, (far, my, mz), sandkings.UnitType.WORKER)
        blind = sandkings.SandKing(colony.colony_id, (mx, my + 1, mz), sandkings.UnitType.WORKER)
        enemy = sandkings.SandKing(sim.colonies[1].colony_id, (far, my + 1, mz), sandkings.UnitType.SOLDIER)
        sim.colonies[1].units.append(enemy)
        for _ in range(20):
            sim._spawn_memory_tick(saw, colony)
            sim._spawn_memory_tick(blind, colony)
        assert saw.working_memory.read() == "A" and blind.working_memory.read() is None
        sandkings.SPAWN_WORKING_MEMORY_ENABLED = True
        called = []
        sim._step_toward = lambda unit, target, col: called.append(unit) or True
        sim.colonies[1].units.clear()           # enemy gone: the worker walks home on memory alone
        _clear_food(sim, saw.position)          # adjacent food is grabbed before the recall
        sim._execute_unit_ai(saw, colony)
        assert saw in called
    finally:
        sandkings.SPAWN_WORKING_MEMORY_ENABLED = before


def test_spawn_memory_releases_after_sustained_feeding():
    sim = _sim()
    for c in sim.colonies:
        c.units.clear()
    colony = sim.colonies[0]
    worker = sandkings.SandKing(colony.colony_id, colony.maw.position, sandkings.UnitType.WORKER)
    enemy = sandkings.SandKing(sim.colonies[1].colony_id, colony.maw.position, sandkings.UnitType.SOLDIER)
    sim.colonies[1].units.append(enemy)
    for _ in range(20):
        sim._spawn_memory_tick(worker, colony)
    assert worker.working_memory.read() == "A"
    sim.colonies[1].units.clear()
    worker.fed_last_tick = True
    for _ in range(40):
        sim._spawn_memory_tick(worker, colony)
    assert worker.working_memory.read() == "B"
