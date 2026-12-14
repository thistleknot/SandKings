"""Acceptance tests for SPEC_TERRARIUM_LIVENESS.md.

Preconditions: numpy; no display needed. Failure modes covered: closed food
system regression, absorbing dead state, unkillable maws, cavern collapse,
respawn slot corruption.
"""

import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "sim"))

import numpy as np

from sandkings import (
    BOOTSTRAP_FLOOR,
    FEED_INTERVAL,
    HARVEST_YIELD,
    MAW_MAX_HEALTH,
    RESPAWN_DELAY,
    RESPAWN_FOOD,
    Colony,
    ColonyGenome,
    SandKing,
    SandKingsSimulation,
    UnitType,
    VoxelType,
    VoxelWorld,
)


def make_sim(seed: int = 11, **kwargs) -> SandKingsSimulation:
    random.seed(seed)
    np.random.seed(seed)
    return SandKingsSimulation(width=40, height=30, depth=12, num_colonies=3, **kwargs)


# --- Terrain (T8) ---

def test_terrain_height_variation_and_bounds():
    world = VoxelWorld(80, 40, 20, seed=7)
    substrate = 20 // 5
    heights = np.array([[world.surface_z(x, y) for y in range(1, 39)]
                        for x in range(1, 79)], dtype=float)
    assert heights.std() > 1.5, f"terrain too flat: std={heights.std():.2f}"
    interior = heights[(heights > 0)]
    assert interior.max() <= int(0.85 * 20) + 1, "surface above bound (+1 for surface food)"


def test_terrain_caverns_strata_glass_and_settled():
    world = VoxelWorld(80, 40, 20, seed=7)
    substrate = 20 // 5
    v = world.voxels
    # caverns: AIR strictly between substrate and some column's surface
    interior_air = 0
    for x in range(1, 79):
        for y in range(1, 39):
            top = world.surface_z(x, y)
            col = v[x, y, substrate:top]
            interior_air += int((col == VoxelType.AIR.value).sum())
    assert interior_air > 0, "no caverns generated"
    # strata: STONE above the substrate line
    assert (v[1:-1, 1:-1, substrate:] == VoxelType.STONE.value).any(), "no strata stone"
    # glass shell intact
    assert (v[0, :, :] == VoxelType.GLASS.value).all()
    assert (v[-1, :, :] == VoxelType.GLASS.value).all()
    assert (v[:, 0, :] == VoxelType.GLASS.value).all()
    assert (v[:, -1, :] == VoxelType.GLASS.value).all()
    assert (v[:, :, 0] == VoxelType.GLASS.value).all()
    # gravity-settled: apply_gravity is a no-op
    before = v.copy()
    world.apply_gravity()
    assert np.array_equal(before, world.voxels), "terrain not settled at generation"


def test_terrain_generates_at_tiny_depth():
    world = VoxelWorld(20, 10, 5, seed=3)  # existing viewer tests use this size
    assert world.voxels.shape == (20, 10, 5)


# --- Feeding (T1) ---

def test_feeding_places_surface_food_and_floors_reserves():
    sim = make_sim()
    starving = sim.colonies[0]
    starving.units.clear()
    starving.maw.food_stored = 1
    before = (sim.world.voxels == VoxelType.FOOD.value).copy()
    placed = sim._feed_terrarium()
    after = sim.world.voxels == VoxelType.FOOD.value
    new_food = np.argwhere(after & ~before)
    assert placed >= 4 * len(sim.colonies) * 0.5, f"too little food placed: {placed}"
    assert len(new_food) == placed
    for x, y, z in new_food:
        assert not before[x, y, z], "was AIR before"
        assert sim.world.voxels[x, y, z - 1] != VoxelType.AIR.value, "food must rest on terrain"
    assert starving.maw.food_stored >= BOOTSTRAP_FLOOR


# --- Bootstrap (T2) ---

def test_bootstrap_revives_unitless_colony():
    sim = make_sim()
    colony = sim.colonies[0]
    colony.units.clear()
    colony.maw.food_stored = 5
    sim.step()
    assert len(colony.units) == 1
    assert colony.units[0].unit_type == UnitType.WORKER


# --- Maw combat + regen (T4) ---

def test_maw_takes_siege_damage_and_regens():
    sim = make_sim()
    attacker_colony, target_colony = sim.colonies[0], sim.colonies[1]
    mx, my, mz = target_colony.maw.position
    soldier = SandKing(attacker_colony.colony_id, (mx + 1, my, mz), UnitType.SOLDIER)
    attacker_colony.units.append(soldier)
    hp_before = target_colony.maw.health
    sim._resolve_conflicts()
    assert target_colony.maw.health == hp_before - soldier.attack
    # regen blocked while besieged
    sim._apply_maw_regen()
    assert target_colony.maw.health == hp_before - soldier.attack
    # regen resumes when the siege lifts
    attacker_colony.units.remove(soldier)
    sim._apply_maw_regen()
    assert target_colony.maw.health > hp_before - soldier.attack


# --- Colony death cascade (T5) + respawn (T6) ---

def test_maw_death_cascade_and_respawn():
    sim = make_sim()
    victim = sim.colonies[2]
    victim_id = victim.colony_id
    dead_genome_aggression = victim.genome.aggression
    unit_positions = [u.position for u in victim.units]
    victim.maw.take_damage(MAW_MAX_HEALTH + 1)
    assert not victim.maw.alive

    sim._check_maw_deaths()
    assert victim_id in sim.pending_respawns
    assert sim.pending_respawns[victim_id] == sim.step_count + RESPAWN_DELAY
    assert not victim.units, "fallen colony's units become corpses"
    for pos in unit_positions:
        assert sim.world.voxels[pos] == VoxelType.CORPSE.value
    assert not (sim.world.ownership == victim_id).any(), "ownership cleared"
    assert not sim.pheromones.trails[:, :, :, victim_id, :].any(), "pheromones zeroed"

    # not due yet
    sim._process_respawns()
    assert not sim.colonies[2].is_alive()

    # fast-forward and respawn
    sim.step_count += RESPAWN_DELAY
    sim._process_respawns()
    arrival = sim.colonies[2]
    assert arrival.is_alive()
    assert arrival.colony_id == victim_id, "slot keeps its id (color + pheromone channel)"
    assert arrival.maw.food_stored <= RESPAWN_FOOD, "arrival food is RESPAWN_FOOD minus starter workers"
    assert len(arrival.units) == 3
    assert victim_id not in sim.pending_respawns
    # min distance from living maws
    w, h, _ = sim.world.dimensions
    min_distance = int(0.1 * ((w**2 + h**2) ** 0.5))
    ax, ay, _ = arrival.maw.position
    for other in sim.colonies:
        if other is arrival or not other.is_alive():
            continue
        ox, oy, _ = other.maw.position
        assert ((ax - ox) ** 2 + (ay - oy) ** 2) ** 0.5 >= min_distance


# --- Worker foraging (T3) ---

def test_worker_forages_distant_food():
    sim = make_sim()
    colony = sim.colonies[0]
    for other in sim.colonies:
        other.units.clear()
    colony.maw.food_stored = 500  # no starvation interference

    # open-air corridor with one worker and food 6 voxels away
    z = sim.world.depth - 2
    sim.world.voxels[2:20, 2:5, z] = VoxelType.AIR.value
    worker = SandKing(colony.colony_id, (3, 3, z), UnitType.WORKER)
    colony.units.append(worker)
    sim.world.voxels[9, 3, z] = VoxelType.FOOD.value

    food_before = colony.maw.food_stored
    for _ in range(20):
        sim._execute_unit_ai(worker, colony)
        if colony.maw.food_stored > food_before:
            break
    assert colony.maw.food_stored == food_before + HARVEST_YIELD, \
        "worker must reach and harvest food within 20 steps"
    assert worker.forage_target is None, "target cleared after harvest"


def test_forage_target_invalidated_when_eaten():
    sim = make_sim()
    colony = sim.colonies[0]
    target = (5, 5, sim.world.depth - 2)
    sim.world.voxels[target] = VoxelType.FOOD.value
    worker = SandKing(colony.colony_id, (20, 20, sim.world.depth - 2), UnitType.WORKER)
    worker.forage_target = target
    colony.units.append(worker)
    sim.world.voxels[target] = VoxelType.AIR.value  # someone else ate it
    sim._execute_unit_ai(worker, colony)
    assert worker.forage_target != target, "stale target must be dropped"


# --- War parties (T10) ---

def test_war_footing_triggers_and_logs():
    from sandkings import WAR_CHEST
    sim = make_sim()
    rich = sim.colonies[0]
    rich.maw.food_stored = WAR_CHEST + 200
    sim.step()
    assert rich.at_war, "hoard forces war footing"
    d = sim._diplomacy()
    target = d.war_target[rich.colony_id]
    assert target is not None, "P5: war has ONE target"
    assert any(f"declares war on Colony {target}" in m for _, m in sim.events)
    declared = sum(1 for _, m in sim.events if "declares war" in m
                   and m.startswith(f"Colony {rich.colony_id}"))
    sim.step()
    declared_after = sum(1 for _, m in sim.events if "declares war" in m
                         and m.startswith(f"Colony {rich.colony_id}"))
    assert declared_after == declared, "target is sticky - no re-declaration"
    rich.maw.food_stored = 10
    sim.step()
    assert not rich.at_war, "war ends when the hoard is spent"


def test_war_soldier_marches_beyond_foraging_range():
    sim = make_sim()
    colony, enemy = sim.colonies[0], sim.colonies[1]
    for c in sim.colonies:
        c.units.clear()
    colony.at_war = True
    sim._diplomacy().war_target[colony.colony_id] = enemy.colony_id  # P5 scope
    # soldier far from every unit and far from the enemy maw
    z = sim.world.depth - 2
    sim.world.voxels[1:-1, 1:-1, z] = VoxelType.AIR.value
    start = (3, 3, z)
    soldier = SandKing(colony.colony_id, start, UnitType.SOLDIER)
    colony.units.append(soldier)
    colony.genome.aggression = 1.0  # deterministic engage roll
    mx, my, _ = enemy.maw.position
    d0 = abs(start[0] - mx) + abs(start[1] - my)
    assert d0 > colony.genome.foraging_range, "test premise: maw out of range"
    moved = False
    for _ in range(3):
        sim._execute_unit_ai(soldier, colony)
        d1 = abs(soldier.position[0] - mx) + abs(soldier.position[1] - my)
        if d1 < d0:
            moved = True
            break
    assert moved, "at-war soldier must march toward the distant enemy maw"


# --- Scouts (T11) ---

def test_scout_surveys_food_into_colony_intel():
    sim = make_sim()
    colony = sim.colonies[0]
    for c in sim.colonies:
        c.units.clear()
    z = sim.world.depth - 2
    sim.world.voxels[1:-1, 1:-1, z] = VoxelType.AIR.value
    # remove all terrain food/corpses so the planted voxel is the only find
    for vt in (VoxelType.FOOD.value, VoxelType.CORPSE.value):
        sim.world.voxels[sim.world.voxels == vt] = VoxelType.AIR.value
    scout = SandKing(colony.colony_id, (5, 5, z), UnitType.SCOUT)
    colony.units.append(scout)
    food_pos = (5 + colony.genome.foraging_range + 3, 5, z)  # beyond worker range
    sim.world.voxels[food_pos] = VoxelType.FOOD.value
    sim._execute_unit_ai(scout, colony)
    assert food_pos in colony.known_food, "scout must report distant food"
    # a worker with nothing in personal range pulls the intel
    worker = SandKing(colony.colony_id, (5, 5, z), UnitType.WORKER)
    colony.units.append(worker)
    sim._execute_unit_ai(worker, colony)
    assert worker.forage_target == food_pos, "worker must adopt scout intel"


def test_scout_alarm_deposits_danger_and_flees():
    from sandkings import PheromoneType, SCOUT_ALARM_RANGE
    sim = make_sim()
    colony, enemy_colony = sim.colonies[0], sim.colonies[1]
    for c in sim.colonies:
        c.units.clear()
    z = sim.world.depth - 2
    sim.world.voxels[1:-1, 1:-1, z] = VoxelType.AIR.value
    scout_pos = (10, 10, z)
    scout = SandKing(colony.colony_id, scout_pos, UnitType.SCOUT)
    colony.units.append(scout)
    enemy = SandKing(enemy_colony.colony_id, (12, 10, z), UnitType.SOLDIER)
    enemy_colony.units.append(enemy)
    sim._execute_unit_ai(scout, colony)
    strength = sim.pheromones.get_strength(scout_pos, colony.colony_id,
                                           PheromoneType.DANGER)
    assert strength > 0, "alarm pheromone deposited at sighting position"
    assert scout.position[0] < scout_pos[0], "scout fled away from the enemy"


def test_stale_known_food_dropped():
    sim = make_sim()
    colony = sim.colonies[0]
    stale = (5, 5, sim.world.depth - 2)
    colony.known_food = [stale]
    assert sim._pull_known_food(colony, (1, 1, 1)) is None
    assert colony.known_food == [], "stale intel purged on read"


# --- Sandstorms (T12) ---

def test_storm_transports_sand_and_stays_settled():
    sim = make_sim()
    sim.storm_until = sim.step_count + 10
    sim._storm_wind = (1, 0)
    before = sim.world.voxels.copy()
    for _ in range(5):
        sim._blow_sand()
    assert not np.array_equal(before, sim.world.voxels), "storm must reshape terrain"
    settled = sim.world.voxels.copy()
    sim.world.apply_gravity()
    assert np.array_equal(settled, sim.world.voxels), "drifts must be settled"
    total_sand_before = (before == VoxelType.SAND.value).sum()
    total_sand_after = (sim.world.voxels == VoxelType.SAND.value).sum()
    assert total_sand_after == total_sand_before, "wind moves sand, never creates/destroys it"


def test_storm_lifecycle_events():
    import sandkings as sk
    sim = make_sim(seed=13)
    old_interval, old_chance = sk.STORM_INTERVAL, sk.STORM_CHANCE
    sk.STORM_INTERVAL, sk.STORM_CHANCE = 5, 1.0  # force a storm promptly
    try:
        while sim.storm_until == 0:
            sim.step()
        sk.STORM_CHANCE = 0.0  # no follow-up storms; let this one end
        for _ in range(sk.STORM_DURATION + 2):
            sim.step()
    finally:
        sk.STORM_INTERVAL, sk.STORM_CHANCE = old_interval, old_chance
    messages = [m for _, m in sim.events]
    assert any("sandstorm rises" in m for m in messages)
    assert any("sandstorm passes" in m for m in messages)
    assert sim.storm_until <= sim.step_count, "storm ended"


# --- Persistence (T13) ---

def test_checkpoint_roundtrip(tmp_path=None):
    import tempfile
    from sandkings import load_checkpoint, save_checkpoint
    sim = make_sim(seed=21)
    for _ in range(40):
        sim.step()
    with tempfile.TemporaryDirectory() as tmp:
        db = os.path.join(tmp, "terrarium.db")
        assert load_checkpoint(db) is None, "missing db loads as None"
        save_checkpoint(sim, db)
        sim.step()  # diverge, then save a later checkpoint
        save_checkpoint(sim, db)
        loaded = load_checkpoint(db)
        assert loaded.step_count == sim.step_count, "latest checkpoint wins"
        assert np.array_equal(loaded.world.voxels, sim.world.voxels)
        assert np.array_equal(loaded.world.ownership, sim.world.ownership)
        assert len(loaded.colonies) == len(sim.colonies)
        for a, b in zip(loaded.colonies, sim.colonies):
            assert len(a.units) == len(b.units)
            assert a.maw.food_stored == b.maw.food_stored
            assert a.maw.health == b.maw.health
        assert loaded.pending_respawns == sim.pending_respawns
        assert list(loaded.events) == list(sim.events)
        loaded.step()  # resumed sim must be steppable
        assert loaded.step_count == sim.step_count + 1


def test_checkpoint_history_is_bounded():
    """Regression: save_checkpoint pruned to CHECKPOINT_KEEP rows. It used to
    INSERT a new full-sim pickle every autosave and never delete, so a long run
    grew the db without limit (~3.9 GB at 268k steps) until the volume filled and
    the write meant to preserve state failed. load must still return the latest."""
    import sqlite3
    import tempfile
    from sandkings import (CHECKPOINT_KEEP, load_checkpoint, save_checkpoint)
    sim = make_sim(seed=21)
    with tempfile.TemporaryDirectory() as tmp:
        db = os.path.join(tmp, "terrarium.db")
        for _ in range(CHECKPOINT_KEEP + 5):   # more saves than the retention cap
            sim.step()
            save_checkpoint(sim, db)
        conn = sqlite3.connect(db)
        try:
            rows = conn.execute("SELECT COUNT(*) FROM checkpoints").fetchone()[0]
        finally:
            conn.close()
        assert rows == CHECKPOINT_KEEP, (
            f"history must be bounded to {CHECKPOINT_KEEP} rows, found {rows}")
        loaded = load_checkpoint(db)
        assert loaded is not None and loaded.step_count == sim.step_count, (
            "the newest checkpoint must still load after pruning")


def test_checkpoint_incompatible_loads_fresh_not_crash():
    """Resume-by-default: a version mismatch or corrupt state returns None
    (start fresh) instead of crashing the resume path."""
    import sqlite3
    import tempfile
    from sandkings import (CHECKPOINT_VERSION, load_checkpoint,
                           save_checkpoint)
    sim = make_sim(seed=5)
    for _ in range(20):
        sim.step()
    with tempfile.TemporaryDirectory() as tmp:
        db = os.path.join(tmp, "t.db")
        save_checkpoint(sim, db)
        assert load_checkpoint(db) is not None, "compatible resumes"
        conn = sqlite3.connect(db)
        conn.execute("UPDATE checkpoints SET version='0.0-ancient'")
        conn.commit()
        conn.close()
        assert load_checkpoint(db) is None, "version mismatch -> fresh"
        conn = sqlite3.connect(db)
        conn.execute("UPDATE checkpoints SET version=?, state=?",
                     (CHECKPOINT_VERSION, b"not a pickle"))
        conn.commit()
        conn.close()
        assert load_checkpoint(db) is None, "corrupt state -> fresh, no crash"


def test_checkpoint_loads_across_script_module_identity():
    """A checkpoint saved by `python sandkings.py` (classes under __main__)
    must load via `import sandkings` (SPEC T13 portability)."""
    import subprocess
    import tempfile
    from sandkings import load_checkpoint

    repo = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with tempfile.TemporaryDirectory() as tmp:
        db = os.path.join(tmp, "tank.db")
        env = dict(os.environ, SDL_VIDEODRIVER="dummy", PYTHONIOENCODING="utf-8")
        result = subprocess.run(
            [sys.executable, os.path.join("sim", "sandkings.py"), "--live", "--steps", "8",
             "--persist", db], cwd=repo, env=env, capture_output=True, timeout=300)
        assert result.returncode == 0, result.stderr.decode(errors="replace")[-500:]
        sim = load_checkpoint(db)
        assert sim is not None and sim.step_count == 8
        sim.step()  # must keep stepping in module context


def test_checkpoint_roundtrip_neural():
    import tempfile
    from sandkings import NEURAL_AVAILABLE, load_checkpoint, save_checkpoint
    if not NEURAL_AVAILABLE:
        return
    from neural_hive import HiveMindBrain, SoldierLayer
    sim = make_sim(seed=22)
    for colony in sim.colonies:
        colony.genome.use_neural = True
        colony.genome.brain = HiveMindBrain()
        for unit in colony.units:
            if unit.unit_type == UnitType.SOLDIER:
                unit.brain_layer = SoldierLayer()
    for _ in range(10):
        sim.step()
    with tempfile.TemporaryDirectory() as tmp:
        db = os.path.join(tmp, "terrarium.db")
        save_checkpoint(sim, db)
        loaded = load_checkpoint(db)
        assert loaded.colonies[0].genome.brain is not None, "brains survive the pickle"
        loaded.step()


# --- Outcome fitness in evolution sims (T14) ---

def test_outcome_fitness_dominates_time():
    from sandkings_evolution import SandKingsMapElites, SandKingsPhenotype

    me = SandKingsMapElites()
    slow_survivor = SandKingsPhenotype(genome=ColonyGenome())
    slow_survivor.outputs = {'survival_time': 2000, 'survived': 1.0,
                             'enemies_eliminated': 0, 'enemy_kills': 0,
                             'population_peak': 50, 'territory_size': 500}
    conqueror = SandKingsPhenotype(genome=ColonyGenome())
    conqueror.outputs = {'survival_time': 300, 'survived': 1.0,
                         'enemies_eliminated': 2, 'enemy_kills': 10,
                         'population_peak': 20, 'territory_size': 100}
    assert me.get_fitness(conqueror) > me.get_fitness(slow_survivor), \
        "eliminating enemies must beat merely lasting longer"


def test_enhanced_sim_maw_sieges_are_terminal():
    from sandkings_evolution import EnhancedSandKingsSimulation

    random.seed(31)
    np.random.seed(31)
    sim = EnhancedSandKingsSimulation(width=40, height=30, depth=12, num_colonies=3)
    attacker, victim = sim.colonies[0], sim.colonies[1]
    mx, my, mz = victim.maw.position
    soldier = SandKing(attacker.colony_id, (mx + 1, my, mz), UnitType.SOLDIER)
    attacker.units.append(soldier)
    victim.maw.health = soldier.attack  # one hit from falling
    sim._apply_maw_siege_damage()
    sim._check_maw_deaths()
    assert not victim.is_alive(), "enhanced sims can eliminate colonies now"
    assert victim.colony_id in sim.pending_respawns
    # evaluation never processes respawns: elimination is terminal
    sim.step_count += 10_000
    for _ in range(3):
        sim.step()
    assert not sim.colonies[1].is_alive(), "no respawn during evaluation"


# --- Maw migration (T15) ---

def test_wounded_maw_flees_attacker():
    from sandkings import MAW_MAX_HEALTH, MAW_MIGRATE_COST, MAW_MIGRATE_HEALTH

    sim = make_sim(seed=41)
    colony, enemy_colony = sim.colonies[0], sim.colonies[1]
    for c in sim.colonies:
        c.units.clear()
    maw = colony.maw
    mx, my, mz = maw.position
    enemy = SandKing(enemy_colony.colony_id, (mx + 2, my, mz), UnitType.SOLDIER)
    enemy_colony.units.append(enemy)
    maw.health = MAW_MAX_HEALTH * MAW_MIGRATE_HEALTH - 1
    food_before = maw.food_stored

    sim._migrate_threatened_maws()
    assert maw.position != (mx, my, mz), "wounded maw must crawl"
    assert maw.position[0] < mx, "away from the attacker"
    assert maw.food_stored == food_before - MAW_MIGRATE_COST
    assert maw.fleeing
    assert any("Maw flees" in m for _, m in sim.events)
    n_events = sum(1 for _, m in sim.events if "Maw flees" in m)
    sim._migrate_threatened_maws()  # second crawl: no duplicate event
    assert sum(1 for _, m in sim.events if "Maw flees" in m) == n_events

    # threat removed: flight ends
    enemy_colony.units.clear()
    sim._migrate_threatened_maws()
    assert not maw.fleeing


def test_healthy_maw_stays_put():
    sim = make_sim(seed=42)
    colony, enemy_colony = sim.colonies[0], sim.colonies[1]
    maw = colony.maw
    mx, my, mz = maw.position
    enemy_colony.units.append(
        SandKing(enemy_colony.colony_id, (mx + 1, my, mz), UnitType.SOLDIER))
    sim._migrate_threatened_maws()
    assert maw.position == (mx, my, mz), "healthy maws hold their ground"


# --- Vectorized CA parity (perf fix must preserve semantics) ---

def _territory_spread_reference(world, colonies):
    """Original per-voxel implementation of the Conway territory rules."""
    new_ownership = world.ownership.copy()
    for colony in colonies:
        if not colony.is_alive():
            continue
        coords = np.where(world.ownership == colony.colony_id)
        for x, y, z in zip(*coords):
            neighbors = world.get_neighbors_3d((x, y, z), radius=1)
            same = sum(1 for n in neighbors
                       if world.ownership[n] == colony.colony_id)
            if same < 2 or same > 5:
                new_ownership[x, y, z] = -1
            for nx, ny, nz in neighbors:
                if (world.ownership[nx, ny, nz] == -1 and
                        world.get_voxel(nx, ny, nz) == VoxelType.AIR):
                    count = sum(1 for nn in world.get_neighbors_3d((nx, ny, nz))
                                if world.ownership[nn] == colony.colony_id)
                    if count >= 3:
                        new_ownership[nx, ny, nz] = colony.colony_id
    return new_ownership


def test_territory_spread_matches_reference():
    from sandkings import CellularAutomata
    sim = make_sim(seed=5)
    rng = np.random.default_rng(5)
    # scatter random territory for every colony through the air
    for colony in sim.colonies:
        cells = rng.integers([1, 1, 1], np.array(sim.world.dimensions) - 1, size=(60, 3))
        for x, y, z in cells:
            if sim.world.voxels[x, y, z] == VoxelType.AIR.value:
                sim.world.ownership[x, y, z] = colony.colony_id
    expected = _territory_spread_reference(sim.world, sim.colonies)
    CellularAutomata.apply_territory_spread(sim.world, sim.colonies)
    assert np.array_equal(sim.world.ownership, expected), \
        "vectorized CA diverges from the reference rules"


def test_checkpoint_with_active_story_log():
    import tempfile
    from sandkings import save_checkpoint, load_checkpoint
    from story_log import StoryLog
    sim = SandKingsSimulation(width=40, height=28, depth=12, num_colonies=2)
    with tempfile.TemporaryDirectory() as tmp:
        log_path = os.path.join(tmp, "story.jsonl")
        db = os.path.join(tmp, "terrarium.db")
        sim.story_log = StoryLog(log_path, every=1)
        try:
            sim.step()
            save_checkpoint(sim, db)
            loaded = load_checkpoint(db)
            assert loaded is not None and loaded.step_count == sim.step_count
            assert loaded.story_log is None
            sim.step()
        finally:
            sim.story_log.close()
        with open(log_path, encoding="utf-8") as fh:
            lines = [l for l in fh if l.strip()]
        assert len(lines) == 2


def test_unit_identity_after_resume():
    import tempfile
    from sandkings import save_checkpoint, load_checkpoint
    sim_a = SandKingsSimulation(width=40, height=28, depth=12, num_colonies=2)
    sim_b = SandKingsSimulation(width=40, height=28, depth=12, num_colonies=2)
    sim_a.colonies[0].maw.food_stored = 500
    n_before_a = len(sim_a.colonies[0].units)
    sim_a.colonies[0].spawn_unit(UnitType.WORKER, sim_a.step_count)
    sim_b.colonies[0].maw.food_stored = 500
    sim_b.colonies[0].spawn_unit(UnitType.WORKER, sim_b.step_count)
    assert len(sim_a.colonies[0].units) == n_before_a + 1
    with tempfile.TemporaryDirectory() as tmp:
        db = os.path.join(tmp, "terrarium.db")
        save_checkpoint(sim_a, db)
        loaded = load_checkpoint(db)
        loaded.colonies[0].maw.food_stored = 500
        n_before_l = len(loaded.colonies[0].units)
        loaded.colonies[0].spawn_unit(UnitType.WORKER, loaded.step_count)
        all_ids = [u.unit_id for c in loaded.colonies for u in c.units]
        assert len(loaded.colonies[0].units) == n_before_l + 1
        assert len(all_ids) == len(set(all_ids)), f"duplicate unit_ids: {all_ids}"


def test_neat_registry_continuity():
    import tempfile
    import neat
    from sandkings import save_checkpoint, load_checkpoint
    neat.reset_registry()
    reg = neat.registry()
    i0 = reg.innovation(0, 10)
    sim = SandKingsSimulation(width=40, height=28, depth=12, num_colonies=2)
    with tempfile.TemporaryDirectory() as tmp:
        db = os.path.join(tmp, "terrarium.db")
        save_checkpoint(sim, db)
        neat.reset_registry()
        loaded = load_checkpoint(db)
        assert loaded is not None
        i_same = neat.registry().innovation(0, 10)
        i_next = neat.registry().innovation(1, 10)
        assert i_same == i0
        assert i_next != i0


def test_incompatible_checkpoint_preserved():
    import sqlite3
    import tempfile
    from sandkings import save_checkpoint, CHECKPOINT_KEEP
    sim = SandKingsSimulation(width=40, height=28, depth=12, num_colonies=2)
    with tempfile.TemporaryDirectory() as tmp:
        db = os.path.join(tmp, "terrarium.db")
        conn = sqlite3.connect(db)
        conn.execute(
            "CREATE TABLE checkpoints (id INTEGER PRIMARY KEY AUTOINCREMENT, "
            "step INTEGER NOT NULL, saved_at TEXT NOT NULL, version TEXT NOT NULL, state BLOB NOT NULL)"
        )
        conn.execute(
            "INSERT INTO checkpoints (step, saved_at, version, state) VALUES (1, '2026-01-01', '0.0-ancient', ?)",
            (sqlite3.Binary(b"legacy"),),
        )
        conn.commit()
        conn.close()
        for _ in range(CHECKPOINT_KEEP + 2):
            sim.step()
            save_checkpoint(sim, db)
        conn = sqlite3.connect(db)
        versions = [r[0] for r in conn.execute("SELECT version FROM checkpoints ORDER BY id ASC").fetchall()]
        conn.close()
        assert "0.0-ancient" in versions, "incompatible checkpoint row was pruned"


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print(f"PASS {name}")
    print("all terrarium tests passed")
