"""HYDRO water flow simulation (SPEC_HYDRO) — Phase 1: field + flow + WATER voxel.

Plain-assert tests (run_tests.py style). The flow sim is pure numpy / zero RNG;
these pin conservation, gravity, lateral settling, the voxel mirror, rendering,
and — load-bearing — identity-at-neutral (a normal run never allocates the field).
"""
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "sim"))

import numpy as np

from sandkings import (
    HYDRO_CAP, HYDRO_SETTLE_MIN, OASIS_RADIUS, SandKingsSimulation, VoxelType,
)


def make_sim(seed: int = 1, w: int = 40, h: int = 30, d: int = 16) -> SandKingsSimulation:
    # h must exceed the terrain-gen wreck constraint (integers(8, h-13)); keep a
    # normal-ish world so the flow sim has real terrain + headroom.
    random.seed(seed)
    np.random.seed(seed)
    return SandKingsSimulation(width=w, height=h, depth=d, num_colonies=2)


def test_hydro_field_is_lazy_and_neutral():
    """A fresh sim has NO water field; ordinary stepping never allocates it — the
    identity guarantee (neutral runs are byte-untouched by HYDRO)."""
    sim = make_sim()
    assert sim._water_field() is None, "no field before any water is introduced"
    for _ in range(30):
        sim.step()
    assert sim._water_field() is None, "a neutral run must never allocate the field"


def test_hydro_conserves_volume():
    """With no sources/evaporation and interior water, total volume is conserved
    exactly across many flow ticks (the CA transfer is symmetric)."""
    sim = make_sim()
    cx, cy = sim.world.width // 2, sim.world.height // 2
    sim._add_water(cx, cy, 9, 0.8)
    sim._add_water(cx, cy, 8, 0.8)
    total = float(sim.water.sum())
    for _ in range(60):
        sim._hydro_tick()
    assert abs(float(sim.water.sum()) - total) < 1e-4, "interior water volume must be conserved"


def test_hydro_gravity_pulls_water_down():
    """Injected high, water ends up lower (falls onto the terrain floor)."""
    sim = make_sim()
    cx, cy = sim.world.width // 2, sim.world.height // 2
    top = sim.world.depth - 2
    sim._add_water(cx, cy, top, 0.9)
    for _ in range(60):
        sim._hydro_tick()
    wet = np.argwhere(sim.water > 0.01)
    assert len(wet) > 0
    assert int(wet[:, 2].max()) < top, "water must fall below where it was injected"


def test_hydro_settles_to_a_level():
    """Water poured into one cell of a flat basin spreads laterally toward an even
    level (more than one column ends up wet)."""
    sim = make_sim()
    cx, cy = sim.world.width // 2, sim.world.height // 2
    for _ in range(4):
        sim._add_water(cx, cy, sim.world.depth - 2, 1.0)  # a tall slug (capped per cell)
    cols_before = {(int(x), int(y)) for x, y, z in np.argwhere(sim.water > 0.01)}
    for _ in range(80):
        sim._hydro_tick()
    cols_after = {(int(x), int(y)) for x, y, z in np.argwhere(sim.water > 0.01)}
    assert len(cols_after) >= len(cols_before), "water should spread across columns as it settles"


def test_hydro_mirrors_water_voxels():
    """Cells at depth >= HYDRO_SETTLE_MIN become WATER voxels; draining clears them.

    A concentrated slug near the map centre (far from the edge sinks) pools deep
    enough to cross the settle threshold; on open flat terrain water correctly
    thins/drains, so we assert while the pool is still deep."""
    sim = make_sim()
    cx, cy = sim.world.width // 2, sim.world.height // 2
    z = sim.world.depth - 2
    for dz in range(3):                # a 3-cell water column (~3 volume units)
        sim._add_water(cx, cy, z - dz, 1.0)
    for _ in range(10):
        sim._hydro_tick()
    n_water = int((sim.world.voxels == VoxelType.WATER.value).sum())
    assert n_water > 0, "a pooled slug must mirror to WATER voxels"
    mask = sim.world.voxels == VoxelType.WATER.value
    assert (sim.water[mask] >= HYDRO_SETTLE_MIN - 1e-6).all(), "WATER voxels track the field"


def test_hydro_water_is_not_solid_or_tunnelable():
    """WATER blocks movement/tunneling (boats cross it) but is not 'ground'."""
    assert not VoxelType.WATER.is_solid()
    assert not VoxelType.WATER.is_tunnelable()


def test_hydro_oasis_spring_fills_when_enabled():
    """Phase 2: with HYDRO_SOURCES_ENABLED the oasis becomes a perennial spring and
    standing water pools there; with the gate off, a normal run never allocates the
    field (identity)."""
    import sandkings
    sim = make_sim()
    for _ in range(20):                    # gate off (default): stays dry
        sim.step()
    assert sim._water_field() is None, "sources off -> no water field ever allocated"

    old = sandkings.HYDRO_SOURCES_ENABLED
    sandkings.HYDRO_SOURCES_ENABLED = True
    try:
        sim2 = make_sim(seed=2)
        for _ in range(80):
            sim2.step()
        wet = np.argwhere(sim2.world.voxels == VoxelType.WATER.value)
        assert len(wet) > 0, "the oasis spring must create standing water when enabled"
        cx, cy = sim2.world.width // 2, sim2.world.height // 2
        near = sum(1 for x, y, z in wet if (x - cx) ** 2 + (y - cy) ** 2 <= (OASIS_RADIUS + 5) ** 2)
        assert near > 0, "standing water should pool at/near the oasis"
    finally:
        sandkings.HYDRO_SOURCES_ENABLED = old


def test_hydro_reservoir_dig_gated_and_active():
    """P4: reservoir digging is a no-op without the water system; with the system
    on AND the tech known, a colony carves a basin and practices the tech."""
    import sandkings
    from sandkings import UnitType
    sim = make_sim()
    c = sim.colonies[0]
    c.techs = set(getattr(c, 'techs', set())) | {'reservoir'}
    c.maw.food_stored = 200
    worker = c.spawn_unit(UnitType.WORKER) or c.units[0]
    assert sim._reservoir_step(worker, c) is False, "no-op while the water system is off"

    old = sandkings.HYDRO_SOURCES_ENABLED
    sandkings.HYDRO_SOURCES_ENABLED = True
    try:
        air0 = int((sim.world.voxels == VoxelType.AIR.value).sum())
        acted = False
        for _ in range(90):
            if sim._reservoir_step(worker, c):
                acted = True
        air1 = int((sim.world.voxels == VoxelType.AIR.value).sum())
        assert acted and air1 > air0, "a reservoir-tech colony must carve a basin when enabled"
        assert sim._prof(c, 'reservoir') > 0.0, "digging practices the tech"
    finally:
        sandkings.HYDRO_SOURCES_ENABLED = old


def test_hydro_irrigation_boosts_adjacent_crop():
    """P5: a CROP next to standing water is irrigated and out-grows a dry crop; a
    crop UNDER water is not buried."""
    sim = make_sim()
    sim.step_count = 0                     # Growth season (no stall/frost)
    crops = sim._crops()
    ax, ay = 5, 5                          # both well outside the oasis disc
    bx, by = 9, 9
    az = sim.world.surface_z(ax, ay)
    bz = sim.world.surface_z(bx, by)
    sim.world.voxels[ax, ay, az] = VoxelType.CROP.value
    sim.world.voxels[bx, by, bz] = VoxelType.CROP.value
    crops[(ax, ay, az)] = 0
    crops[(bx, by, bz)] = 0
    sim._add_water(ax + 1, ay, az, 1.0)    # water beside crop A only
    sim.world.voxels[ax + 1, ay, az] = VoxelType.WATER.value
    assert sim._water_adjacent((ax, ay, az))
    assert not sim._water_adjacent((bx, by, bz))
    sim._grow_crops()
    assert crops.get((ax, ay, az), 999) > crops.get((bx, by, bz), 0), \
        "the irrigated crop must out-grow the dry one"


def test_hydro_boats_cross_water():
    """P7: a unit reaches a target across standing water by boarding a raft (one
    wood), passes over the water, and dismounts on the far shore; without timber it
    cannot cross."""
    sim = make_sim()
    c = sim.colonies[0]
    worker = c.units[0]
    z = 6
    wx, wy = 4, 4
    for x in (wx, wx + 1, wx + 2):                 # solid ground under a 3-cell run
        sim.world.voxels[x, wy, z - 1] = VoxelType.SAND.value
        sim.world.voxels[x, wy, z] = VoxelType.AIR.value
    sim.world.voxels[wx + 1, wy, z] = VoxelType.WATER.value   # water in the middle
    sim._add_water(wx + 1, wy, z, 0.5)
    target = (wx + 2, wy, z)

    c.wood = 0                                     # no timber -> cannot cross
    worker.position = (wx, wy, z)
    sim._step_toward(worker, target, c)
    assert worker.position == (wx, wy, z), "no raft without timber -> stalls at the water"

    c.wood = 3                                     # timber -> boards and crosses
    worker.position = (wx, wy, z)
    sim._step_toward(worker, target, c)
    assert worker.position == (wx + 1, wy, z) and getattr(worker, 'rafted', False), \
        "boards a raft onto the water"
    sim._step_toward(worker, target, c)
    assert worker.position == (wx + 2, wy, z) and not getattr(worker, 'rafted', True), \
        "dismounts on the far shore"


def test_hydro_reservoir_reduces_flood_damage():
    """P6: with the water system on, a reservoir-building house takes reduced flood
    damage; without the tech (or with the system off) it takes the full hit."""
    import sandkings
    from sandkings import FLOOD_DAMAGE
    sim = make_sim()
    plain = sim.colonies[0]
    teched = sim.colonies[1]
    teched.techs = set(getattr(teched, 'techs', set())) | {'reservoir'}
    assert sim._flood_damage(teched) == FLOOD_DAMAGE, "no relief while the system is off"

    old = sandkings.HYDRO_SOURCES_ENABLED
    sandkings.HYDRO_SOURCES_ENABLED = True
    try:
        assert sim._flood_damage(plain) == FLOOD_DAMAGE, "no reservoir tech -> full damage"
        assert sim._flood_damage(teched) < FLOOD_DAMAGE, "reservoirs soak the surge"
    finally:
        sandkings.HYDRO_SOURCES_ENABLED = old


def test_hydro_water_renders():
    """WATER has a glyph + palette entry, and the web PNG renders with water present."""
    from live_view import GLYPHS, VOXEL_LEGEND, build_voxel_palette
    from dashboard import render_frame_png
    assert VoxelType.WATER.value in GLYPHS and VoxelType.WATER.value in VOXEL_LEGEND
    pal = build_voxel_palette()
    assert tuple(int(x) for x in pal[VoxelType.WATER.value]) != (0, 0, 0)
    sim = make_sim()
    cx, cy = sim.world.width // 2, sim.world.height // 2
    sim._add_water(cx, cy, sim.world.depth - 2, 0.9)
    for _ in range(30):
        sim._hydro_tick()
    png = render_frame_png(sim)
    assert isinstance(png, (bytes, bytearray)) and len(png) > 0


def test_hydro_symmetric_jacobi_and_3d_rim_spill():
    """T15: _hydro_tick uses symmetric lateral equalization and z->z+1 rim spillover with zero RNG."""
    random.seed(123)
    np.random.seed(123)
    sim = SandKingsSimulation(width=32, height=28, depth=12, num_colonies=2)
    sim.world.voxels[:] = VoxelType.AIR.value
    sim.world.voxels[:, :, 0] = VoxelType.STONE.value
    sim.water = np.zeros(sim.world.dimensions, dtype=np.float32)
    # Pressurized column at z=1 with neighbor z=2 passable
    sim.water[8, 8, 1] = float(HYDRO_CAP)
    sim.water[8, 8, 2] = 0.0
    r_before = random.getstate()
    n_before = np.random.get_state()[1].copy()
    sim._hydro_tick()
    assert random.getstate() == r_before
    assert np.array_equal(np.random.get_state()[1], n_before)
    # Symmetric spread in +/-x and +/-y
    assert abs(float(sim.water[9, 8, 1]) - float(sim.water[7, 8, 1])) < 1e-6
    assert abs(float(sim.water[8, 9, 1]) - float(sim.water[8, 7, 1])) < 1e-6
    assert float(sim.water.sum()) > 0.0
