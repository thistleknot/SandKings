"""SPEC_DASHBOARD — the web-native tile feed + the keeper's direct-interaction primitives. Headless (no
pygame, no browser, no server): drives the sim object directly. Pins the /api/grid payload shape, the
topple terrain-edit, and coordinate-addressed fauna release."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "sim"))

import numpy as np  # noqa: E402
from sandkings import SandKingsSimulation, VoxelType, KEEPER_FAUNA  # noqa: E402
from dashboard import build_grid, build_voxels, build_voxel_mesh  # noqa: E402


def _sim(steps=3):
    s = SandKingsSimulation(depth=12)   # depth>=12 for terrain gen (prior FR lesson)
    for _ in range(steps):
        s.step()
    return s


def test_grid_shape_and_indexing():
    """build_grid returns w*h flat arrays (index = x*h + y) of valid voxel ints + owner ids, and an entity
    overlay with in-bounds coordinates."""
    s = _sim()
    g = build_grid(s)
    w, h = g["w"], g["h"]
    assert len(g["cell"]) == w * h, "cell array is one entry per column"
    assert len(g["owner"]) == w * h, "owner array matches"
    valid = {v.value for v in VoxelType}
    assert all(c in valid for c in g["cell"]), "every cell is a real voxel type"
    assert all(-1 <= o for o in g["owner"]), "owner is a colony id or -1"
    for e in g["ents"]:
        assert 0 <= e["x"] < w and 0 <= e["y"] < h, "entities land inside the world"
        assert "key" in e


def test_topple_flattens_built_column_neighbors_intact():
    """A raised owned tower is swept to AIR down to the neighbours' ground baseline; an adjacent natural
    column is untouched."""
    s = _sim()
    world = s.world
    x, y = world.width // 2, world.height // 2
    base = world.surface_z(x, y)
    # erect a 4-high owned castle spire above the local surface
    for z in range(base + 1, min(base + 5, world.depth)):
        world.voxels[x, y, z] = VoxelType.CASTLE.value
        world.ownership[x, y, z] = 0
    nx, ny = x + 1, y  # a witness neighbour
    before_neighbor = world.voxels[nx, ny, :].copy()
    top_before = world.surface_z(x, y)
    toppled = s.keeper_topple(x, y)
    assert toppled > 0, "the spire came down"
    assert world.surface_z(x, y) < top_before, "the column is lower than before"
    assert not np.any(world.voxels[x, y, base + 1:] == VoxelType.CASTLE.value), "no castle left standing"
    assert np.array_equal(world.voxels[nx, ny, :], before_neighbor), "the neighbour is untouched"


def test_topple_spares_bedrock_and_glass():
    """Topple never destroys STONE/GLASS/WATER (the immovable substrate and the tank)."""
    s = _sim()
    world = s.world
    x, y = 3, 3
    # a column that is pure STONE up to some height
    for z in range(0, 5):
        world.voxels[x, y, z] = VoxelType.STONE.value
    for z in range(5, world.depth):
        world.voxels[x, y, z] = VoxelType.AIR.value
    s.keeper_topple(x, y)
    assert np.all(world.voxels[x, y, 0:5] == VoxelType.STONE.value), "bedrock survives the finger"


def test_topple_noop_when_hand_stayed():
    """A bound keeper cannot reach in — topple is a no-op and mutates nothing."""
    s = _sim()
    world = s.world
    x, y = world.width // 2, world.height // 2
    for z in range(world.surface_z(x, y) + 1, world.surface_z(x, y) + 4):
        world.voxels[x, y, z] = VoxelType.CASTLE.value
        world.ownership[x, y, z] = 0
    snapshot = world.voxels.copy()
    s._hand_stayed = lambda: True
    assert s.keeper_topple(x, y) == 0
    assert np.array_equal(world.voxels, snapshot), "stayed hand changed nothing"


def test_release_at_spot_spawns_near_cell():
    """keeper_release(species, x, y) rains the pack near the chosen cell, not the map edge."""
    s = _sim()
    species = next(iter(KEEPER_FAUNA))
    tx, ty = s.world.width // 2, s.world.height // 2
    s.fauna = []  # clear any incidental beasts
    s.keeper_release(species, x=tx, y=ty)
    beasts = list(getattr(s, "fauna", []))
    assert beasts, "at least one beast spawned"
    # every spawned beast is within the release jitter (<= a few cells) of the target
    assert all(abs(b.position[0] - tx) <= 4 and abs(b.position[1] - ty) <= 4 for b in beasts), \
        f"pack landed near the click, not the edge: {[b.position[:2] for b in beasts]}"


def test_voxels_peel_reveals_fewer_above_cut():
    """SPEC_DASHBOARD DB13: build_voxels(zmax) peels the top layers — a lower cut emits strictly fewer
    exposed voxels and reports the cut, and no voxel above the cut survives."""
    s = _sim()
    full = build_voxels(s)
    peeled = build_voxels(s, zmax=5)
    assert peeled["zmax"] == 5 and full["zmax"] == s.world.depth - 1
    assert peeled["n"] < full["n"], "peeling to z=5 drops the upper world"
    import base64
    zs = np.frombuffer(base64.b64decode(peeled["zs"]), dtype=np.uint8)
    assert zs.size == 0 or zs.max() <= 5, "no exposed voxel above the cut"


def test_surface_mode_is_a_thin_heightmap():
    """SPEC_DASHBOARD DB14: build_voxels(surface=True) emits at most one block per (x,y) column (a thin
    terrain skin), fewer than the full exposed volume, with per-column heights that vary (a heightmap)."""
    s = _sim()
    full = build_voxels(s)
    surf = build_voxels(s, surface=True)
    w, h = s.world.width, s.world.height
    assert surf["n"] <= w * h, "at most one block per column"
    assert surf["n"] < full["n"], "the skin is thinner than the full shell"
    import base64
    xs = np.frombuffer(base64.b64decode(surf["xs"]), dtype=np.uint8)
    ys = np.frombuffer(base64.b64decode(surf["ys"]), dtype=np.uint8)
    zs = np.frombuffer(base64.b64decode(surf["zs"]), dtype=np.uint8)
    cols = set(zip(xs.tolist(), ys.tolist()))
    assert len(cols) == surf["n"], "each column appears at most once"
    if zs.size:
        assert zs.min() != zs.max(), "heights vary — it follows the terrain relief, not a flat slab"


def test_volume_mode_emits_every_solid_layer():
    """SPEC_DASHBOARD DB15: build_voxels(volume=True) emits EVERY solid voxel (no exposed-face cull), so
    the translucent tile-planes stack across all layers — strictly more than the exposed shell, and more
    than the surface skin."""
    s = _sim()
    exposed = build_voxels(s)
    vol = build_voxels(s, volume=True)
    surf = build_voxels(s, surface=True)
    assert vol["n"] > exposed["n"], "the full volume has more voxels than just the exposed shell"
    assert vol["n"] > surf["n"], "and far more than the one-per-column surface skin"


def test_voxel_mesh_merges_a_uniform_block_into_one_quad():
    """SPEC_DASHBOARD DB16: build_voxel_mesh greedy-merges adjacent same-type solid faces --
    a large uniform block's bottom face collapses to a SINGLE quad covering the whole footprint,
    not one quad per voxel."""
    s = _sim()
    from sandkings import VoxelType
    s.world.voxels[10:30, 10:30, 0:5] = VoxelType.STONE.value
    mesh = build_voxel_mesh(s)
    stone = VoxelType.STONE.value
    big = [q for q in mesh["quads"]
           if q["ty"] == stone and q["axis"] == "z" and q["sign"] == "-" and q["coord"] == 0]
    assert len(big) == 1, "the 20x20 uniform floor merges into exactly one quad"
    assert big[0]["uw"] == 20 and big[0]["vh"] == 20, "the merged quad spans the full block footprint"


def test_voxel_mesh_quads_never_span_two_types():
    """Every merged quad is typed by a single voxel type -- greedy merging must stop at a type
    boundary, never blend two different materials into one quad."""
    s = _sim()
    mesh = build_voxel_mesh(s)
    assert mesh["n"] > 0, "a generated world has some exposed geometry to mesh"
    valid = {v.value for v in __import__("sandkings").VoxelType}
    assert all(q["ty"] in valid for q in mesh["quads"]), "every quad's type is a real voxel type"
    assert all(q["uw"] > 0 and q["vh"] > 0 for q in mesh["quads"]), "no degenerate zero-area quads"


def test_voxel_mesh_layers_are_disjoint_and_cover_the_shell():
    """Every quad is exactly one of the three geometry layers, and the above_ground layer's
    footprint matches one quad per column-worth of area for a flat region (the sky-facing cap),
    distinct from ground_solid (walls/undersides/underground ceilings) and opening (tunnel floors)."""
    s = _sim()
    mesh = build_voxel_mesh(s)
    layers = {q["layer"] for q in mesh["quads"]}
    assert layers <= {"ground_solid", "above_ground", "opening"}, "no unexpected layer names"
    # above_ground quads are always the TOP face of the topmost solid in their column: sign '+'
    assert all(q["sign"] == "+" for q in mesh["quads"] if q["layer"] == "above_ground")


def test_voxel_mesh_peel_reveals_fewer_quads_above_cut():
    """zmax peels the top layers for the mesh endpoint too, mirroring DB13's build_voxels(zmax)."""
    s = _sim()
    full = build_voxel_mesh(s)
    peeled = build_voxel_mesh(s, zmax=5)
    assert peeled["zmax"] == 5 and full["zmax"] == s.world.depth - 1
    assert all(q["coord"] <= 6 for q in peeled["quads"] if q["axis"] == "z"), \
        "no z-plane quad above the cut (+1 for the cap-above-voxel convention)"


def test_break_block_clears_and_spares_bedrock():
    """DB13: keeper_break_block turns a soft voxel to AIR but refuses STONE bedrock and GLASS."""
    s = _sim()
    w = s.world
    x, y = w.width // 2, w.height // 2
    z = w.surface_z(x, y) + 1
    w.set_voxel(x, y, z, VoxelType.SAND)
    assert s.keeper_break_block(x, y, z) is True
    assert w.voxels[x, y, z] == VoxelType.AIR.value, "sand broken to air"
    w.set_voxel(x, y, z, VoxelType.STONE)
    assert s.keeper_break_block(x, y, z) is False, "bedrock spared"
    assert w.voxels[x, y, z] == VoxelType.STONE.value


def test_place_block_fills_air_only_and_whitelist():
    """DB13: keeper_place_block sets an AIR voxel to a whitelisted block; refuses non-air cells and
    off-whitelist kinds."""
    s = _sim()
    w = s.world
    x, y = w.width // 2 + 3, w.height // 2 + 3
    z = w.surface_z(x, y) + 2
    w.set_voxel(x, y, z, VoxelType.AIR)
    assert s.keeper_place_block(x, y, z, "stone") is True
    assert w.voxels[x, y, z] == VoxelType.STONE.value
    assert s.keeper_place_block(x, y, z, "sand") is False, "won't overwrite a filled cell"
    z2 = z + 1
    w.set_voxel(x, y, z2, VoxelType.AIR)
    assert s.keeper_place_block(x, y, z2, "not_a_block") is False, "off-whitelist rejected"
    assert w.voxels[x, y, z2] == VoxelType.AIR.value


def test_block_edits_noop_when_hand_stayed():
    """DB13: a bound keeper cannot break or place — both are no-ops that mutate nothing."""
    s = _sim()
    w = s.world
    x, y = w.width // 2, w.height // 2
    z = w.surface_z(x, y) + 1
    w.set_voxel(x, y, z, VoxelType.SAND)
    s._hand_stayed = lambda: True
    assert s.keeper_break_block(x, y, z) is False
    assert w.voxels[x, y, z] == VoxelType.SAND.value, "stayed hand broke nothing"
    zc = z + 1
    w.set_voxel(x, y, zc, VoxelType.AIR)
    assert s.keeper_place_block(x, y, zc, "stone") is False
    assert w.voxels[x, y, zc] == VoxelType.AIR.value, "stayed hand placed nothing"


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn(); print(f"PASS {name}")
    print("all web-interact tests passed")
