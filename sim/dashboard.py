"""The Keeper's Console: a read-only web view of the terrarium (Round 9).

SAFETY (SPEC_DASHBOARD.md DB1): this serves a snapshot of the sim and
injects the EXISTING keeper verbs - nothing more. No endpoint executes
code, evaluates strings, opens an outbound connection, or reaches the
internet. uvicorn binds 127.0.0.1 only. The sim stays a pure function
of its own state; the "breach/terminal" remains in-sim fiction.

Preconditions: fastapi, uvicorn, numpy, pillow. Imports cleanly with no
display and no pygame. Failure modes: a keeper POST for a dead/absent
colony is a safe no-op.
"""

import argparse
import io
import os
import threading
import time
from typing import Dict, List, Optional, Tuple

import numpy as np
from PIL import Image

from sandkings import (
    Colony, KEEPER_FAUNA, SEASONS, SandKingsSimulation, UnitType, VoxelType,
    load_checkpoint,
)

# AR2: the keeper's release whitelist IS the classified roster (no drift);
# cat and the arena temperatures have their own verbs
GARAGE_SPECIES = KEEPER_FAUNA

# DB10: the CC0 tile atlas (Kenney Roguelike/RPG pack, roguelikeSheet_transparent.png). Served from
# 'self' so the DB1 CSP (img-src 'self') admits it; bytes cached at import. None if the asset is absent
# -> the client falls back to its emoji sprites (still web-native, zero-asset).
_ASSET_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
try:
    with open(os.path.join(_ASSET_DIR, "roguelike_atlas.png"), "rb") as _f:
        ATLAS_PNG = _f.read()
except OSError:
    ATLAS_PNG = None

# DB11: Three.js vendored locally (r128) so the isometric voxel view needs no CDN (CSP-forbidden).
try:
    with open(os.path.join(_ASSET_DIR, "three.min.js"), "rb") as _f:
        THREE_JS = _f.read()
except OSError:
    THREE_JS = None

# palette LUT mirroring the glyph renderer (kept local: no pygame import)
_PALETTE = {
    VoxelType.AIR.value: (16, 16, 20),
    VoxelType.SAND.value: (194, 178, 128),
    VoxelType.STONE.value: (50, 50, 50),
    VoxelType.GLASS.value: (70, 80, 82),
    VoxelType.FOOD.value: (60, 220, 70),
    VoxelType.CORPSE.value: (128, 40, 40),
    VoxelType.TUNNEL_WALL.value: (139, 90, 43),
    VoxelType.TILLED.value: (110, 80, 50),
    VoxelType.CROP.value: (80, 160, 60),
    VoxelType.CROP_RIPE.value: (190, 220, 60),
    VoxelType.COPPER_ORE.value: (184, 115, 51),
    VoxelType.GOLD_ORE.value: (255, 208, 0),
    VoxelType.HULL.value: (120, 130, 150),
    VoxelType.SALVAGE.value: (170, 190, 210),
    VoxelType.WOOD.value: (34, 139, 34),
    VoxelType.WOOD_WALL.value: (139, 105, 20),
    VoxelType.WEB.value: (210, 210, 220),
    VoxelType.CASTLE.value: (200, 195, 210),   # pale stone monument (K5)
    VoxelType.WATER.value: (40, 90, 200),      # standing water (HYDRO)
    VoxelType.SHRUB.value: (60, 120, 55),      # growing berry bush
    VoxelType.SHRUB_RIPE.value: (150, 40, 90), # ripe berries
    VoxelType.GRANARY.value: (215, 180, 90),   # granary food store
}


def _palette_lut() -> np.ndarray:
    lut = np.zeros((256, 3), dtype=np.uint8)
    for value, color in _PALETTE.items():
        lut[value] = color
    return lut


def build_state(sim: SandKingsSimulation) -> Dict:
    """DB3: pure JSON snapshot of the terrarium (no mutation)."""
    from chronicle import saga_rows
    from hive_mind_monitor import compose_utterance
    from sandkings import WAGE_ENABLED
    season = sim.season_index()
    weather = [name for attr, name in (
        ("storm_until", "sandstorm"), ("hail_until", "hail"),
        ("flood_until", "flood"), ("cold_until", "cold snap"),
        ("arena_heat_until", "heat wave"),  # AR3: keeper's arena temperature
        ("arena_cold_until", "cold wave"))
        if getattr(sim, attr, 0) > sim.step_count]
    if getattr(sim, 'kw_until', 0) > sim.step_count:  # HH2: the hand's water
        weather.append("deluge" if getattr(sim, 'kw_big', False) else "rain")
    colonies: List[Dict] = []
    for colony in sim.colonies:
        castes = {t.name.lower(): 0 for t in UnitType}
        for unit in colony.units:
            castes[unit.unit_type.name.lower()] += 1
        utterance = ""
        if getattr(colony, 'breached', False) and colony.units:
            utterance = compose_utterance(colony.units[0], colony, sim)
        from sandkings import breakout_progress
        _bp_phase, _bp_frac, _bp_label = breakout_progress(colony)
        colonies.append({
            "id": int(colony.colony_id),
            "house": sim._house(colony) if hasattr(sim, '_house')
            else f"Colony {colony.colony_id}",
            "alive": bool(colony.is_alive()),
            "attitude": (sim.keeper_attitude(colony)
                         if hasattr(sim, 'keeper_attitude') else 'none'),
            "castes": {k: int(v) for k, v in castes.items()},
            "pop": int(len(colony.units)),
            "food": round(float(colony.maw.food_stored), 1),
            "maw_hp": int(round(100 * float(colony.maw.health)
                                / max(1, _maw_max()))),
            "mood": str(_mood(sim, colony)),
            "at_war": bool(getattr(colony, 'at_war', False)),
            "generation": int(getattr(colony, 'generation', 1)),
            "worshipped": bool(getattr(colony, 'worshipped', False)),
            "breached": bool(getattr(colony, 'breached', False)),
            "enlightened": bool(getattr(colony, 'enlightened', False)),  # EN9
            "terminal_uses": int(getattr(colony, 'terminal_uses', 0)),  # BRK-B
            "breach_proximity": round(float(_bp_frac), 2),  # BRK-B: [0,1]
            "breach_phase": str(_bp_phase),  # BRK-B
            "confidence": round(float(getattr(colony, 'confidence', 0.5)), 2),  # DP9
            "favoritism": round(float(getattr(colony, 'favoritism', 0.0)), 2),  # DP9
            "agitation": round(float(getattr(colony, 'agitation', 0.0)), 2),    # DP9
            "stage": int(getattr(colony, 'stage', 1)),
            "augment": int(getattr(colony, 'memory_augment', 0)),
            "brains_goal": str(getattr(getattr(colony, 'maw_desires', None), 'goal_tag', '')),
            "brood_organs": int(len(getattr(colony, 'brood_organs', None) or [])),
            "terrain_jobs": int(len(getattr(colony, 'terrain_jobs', None) or [])),
            "currency": round(float(getattr(colony, 'currency', 0.0)), 1),
            "sentiment": round(float(getattr(colony, 'keeper_sentiment', 0.5)), 2),
            # AW1: aware of the "great other" only post-breakout; before that a
            # nature mood, not a keeper sentiment
            "techs": sorted(getattr(colony, 'techs', set())),  # TE5
            "crafted": sorted(getattr(colony, 'crafted', set())),  # TE13
            "tech_xp": {t: round(float(x), 2)  # TE9 proficiency
                        for t, x in getattr(colony, 'tech_xp', {}).items()},
            "aware": bool(getattr(colony, 'breached', False)),
            "nature_mood": (sim._nature_mood(colony)
                            if not getattr(colony, 'breached', False)
                            and hasattr(sim, '_nature_mood') else ""),
            "utterance": str(utterance),
            "thralls_out": int(sum(1 for u in colony.units
                                   if getattr(u, 'laboring_for', -1) >= 0)),  # units forced to labor
            "thralls_in": int(sum(1 for other in sim.colonies
                                  for u in other.units
                                  if getattr(u, 'laboring_for', -1) == colony.colony_id)),  # units enslaved
        })
    saga = [text for _s, text, _sal in saga_rows(
        getattr(sim, 'chronicle', None) or [], min_salience=4, limit=14)]
    # DB12: the live LLM narrator's recent ages (newest last), fed by the dashboard's CasterThread
    llm_saga = [{"step": t[0], "year": t[1], "season": t[2], "text": t[3]}
                for t in list(getattr(sim, '_llm_saga', []) or [])]
    events = [f"[{step}] {sim._substitute_houses(m)}"
              if hasattr(sim, '_substitute_houses') else f"[{step}] {m}"
              for step, m in list(getattr(sim, 'events', []))[-10:]]

    # Economy: wage contracts (capped at ~20) and bargain modes
    contracts = []
    for c in getattr(sim, 'wage_contracts', [])[:20]:
        if c.get('alive'):
            contracts.append({
                'kind': c.get('kind', ''),
                'buyer': int(c.get('buyer_id', -1)),
                'seller': int(c.get('seller_id', -1)),
                'factor': c.get('factor', ''),
                'w': round(float(c.get('w', 0.0)), 2),
                'fee': round(float(c.get('fee', 0.0)), 2),
            })

    bargain_modes = []
    for pair, mode in getattr(sim, 'bargain_modes', {}).items():
        if mode != 'none':
            ids = list(pair)
            if len(ids) == 2:
                bargain_modes.append({
                    'a': int(ids[0]),
                    'b': int(ids[1]),
                    'mode': str(mode),
                })

    economy_on = bool(getattr(sim, 'bargain_enabled', False)) or WAGE_ENABLED

    return {
        "step": int(sim.step_count),
        "year": int(sim.year() + 1),
        "season": SEASONS[season],
        "dole_pct": int(round(sim.dole_factor() * 100)),
        "drought": bool(getattr(sim, 'drought', False)),
        "water_level": round(float(getattr(sim, 'water_level', 0.6)), 2),
        "water_target": round(float(getattr(sim, 'water_target', 0.6)), 2),
        "sun_hours": round(float(getattr(sim, 'sun_hours', 12)), 1),
        "keeper_influence": round(float(getattr(sim, 'keeper_influence', 0.0)), 2),
        "keeper_influence_word": (sim.keeper_influence_word()
                                  if hasattr(sim, 'keeper_influence_word') else ""),
        "keeper_bound": bool(getattr(sim, 'keeper_bound', False)),
        "keeper_bound_by": str(getattr(sim, 'keeper_bound_by', "")),
        "weather": weather,
        "grains_minted": round(float(getattr(sim, 'grains_minted', 0.0)), 1),
        "world": [int(sim.world.width), int(sim.world.height)],
        "colonies": colonies,
        "saga": saga,
        "saga_llm": llm_saga,
        "events": events,
        "contracts": contracts,
        "bargain_modes": bargain_modes,
        "economy_on": economy_on,
        "keeper": {
            "auto": bool(getattr(sim, 'keeper_auto', True)),
            "gifts_given": list(getattr(sim, 'gifts_given', [])),
            "gift_on_ground": getattr(sim, 'gift', None) is not None,
        },
    }


def _maw_max() -> float:
    from sandkings import MAW_MAX_HEALTH
    return MAW_MAX_HEALTH


def _mood(sim: SandKingsSimulation, colony: Colony) -> str:
    if not colony.is_alive():
        return "fallen"
    try:
        return sim._monitor(colony.colony_id).colony_thought(sim, colony)
    except Exception:
        return "..."


def render_frame_png(sim: SandKingsSimulation, scale: int = 640) -> bytes:
    """DB4: top-down PNG via numpy + PIL; no pygame, no display."""
    world = sim.world
    w, h, d = world.width, world.height, world.depth
    lut = _palette_lut()
    vox = world.voxels
    # first non-air column looking down (surface view)
    top = np.full((w, h), VoxelType.AIR.value, dtype=np.uint8)
    for z in range(d - 1, -1, -1):
        layer = vox[:, :, z]
        mask = (top == VoxelType.AIR.value) & (layer != VoxelType.AIR.value)
        top[mask] = layer[mask]
    img = lut[top]  # (w, h, 3)
    # owned surface tint
    own = world.ownership[:, :, d - 1]
    for colony in sim.colonies:
        if not colony.is_alive():
            continue
        cmask = own == colony.colony_id
        col = np.array(colony.color, dtype=np.float32)
        img[cmask] = (0.55 * img[cmask] + 0.45 * col).astype(np.uint8)
    # X-RAY: reveal subsurface tunnels (owned carved AIR) from this top-down
    # surface projection, else the warren is invisible. Columns with a tunnel
    # get a dim ghost of the digging house's color.
    air = VoxelType.AIR.value
    # a genuine subsurface tunnel = owned carved AIR with SOLID ground above it
    _solid = (vox != air) & (vox != VoxelType.WATER.value)
    _solid_above = np.zeros_like(_solid)
    _solid_above[:, :, :-1] = np.cumsum(_solid[:, :, ::-1], axis=2)[:, :, ::-1][:, :, 1:] > 0
    tunnel3d = (vox == air) & (world.ownership >= 0) & _solid_above
    has_tunnel = tunnel3d.any(axis=2)
    if has_tunnel.any():
        z_top = (d - 1) - np.argmax(tunnel3d[:, :, ::-1], axis=2)   # topmost tunnel z
        owner = np.take_along_axis(world.ownership, z_top[:, :, None], axis=2)[:, :, 0]
        for colony in sim.colonies:
            m = has_tunnel & (owner == colony.colony_id)
            if m.any():
                ghost = np.array(colony.color, dtype=np.float32)   # clear, not faint
                img[m] = (0.45 * img[m] + 0.55 * ghost).astype(np.uint8)
    # overlays (drawn at cell resolution, upscaled after)
    for (x, y) in getattr(sim, 'flood_cells', None) or ():
        if 0 <= x < w and 0 <= y < h:
            img[x, y] = (60, 110, 220)
    for (fx, fy, _fz) in getattr(sim, 'fires', None) or {}:
        if 0 <= fx < w and 0 <= fy < h:
            img[fx, fy] = (255, 140, 0)
    for (cx, cy, _cz) in getattr(sim, 'carvings', None) or {}:
        if 0 <= cx < w and 0 <= cy < h:
            img[cx, cy] = (255, 235, 170)
    for colony in sim.colonies:
        for unit in colony.units:
            ux, uy = unit.position[0], unit.position[1]
            if 0 <= ux < w and 0 <= uy < h:
                img[ux, uy] = ((170, 110, 50) if getattr(unit, 'rafted', False)
                               else colony.color)   # rafted units ride a wood raft
        if colony.is_alive():
            mx, my = colony.maw.position[0], colony.maw.position[1]
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    if 0 <= mx + dx < w and 0 <= my + dy < h:
                        img[mx + dx, my + dy] = (255, 240, 40)
    for beast in getattr(sim, 'fauna', None) or []:
        bx, by = beast.position[0], beast.position[1]
        if 0 <= bx < w and 0 <= by < h:
            img[bx, by] = (200, 80, 220)
    # (w,h,3) with x as rows -> transpose to (h,w,3) for image orientation
    pil = Image.fromarray(np.transpose(img, (1, 0, 2)), "RGB")
    target_w = max(w, scale)
    pil = pil.resize((target_w, int(target_w * h / w)), Image.NEAREST)
    buf = io.BytesIO()
    pil.save(buf, format="PNG")
    return buf.getvalue()


def build_grid(sim: SandKingsSimulation, zmax: Optional[int] = None) -> Dict:
    """SPEC_DASHBOARD: a compact top-down surface grid for the browser's own tile renderer — integers,
    not RGB, so the client blits sprites itself (no PNG mirror). Pure read.

    `cell`/`owner` are row-major by x (index = x*h + y): `cell` = the top non-air voxel type at that
    column, `owner` = the colony that owns it (-1 = unowned). `ents` overlays units/maws/beasts at their
    surface (x, y) with a sprite `key`. `colors` maps owner id -> [r,g,b] for the client tint.

    DB11 z-drill: `zmax` peels the top layers away — only z <= zmax is projected, so tunnels and the
    underground reveal as you lower it (default None = the full surface)."""
    world = sim.world
    w, h, d = world.width, world.height, world.depth
    zc = (d - 1) if zmax is None else int(max(0, min(d - 1, zmax)))
    vox = world.voxels[:, :, :zc + 1]                                    # peel: ignore everything above zc
    zar = np.arange(zc + 1)[None, None, :]
    topz = np.where(vox != VoxelType.AIR.value, zar, -1).max(axis=2)      # (w,h) top non-air z, -1 if all air
    topc = np.clip(topz, 0, zc)
    cell = np.take_along_axis(vox, topc[:, :, None], axis=2)[:, :, 0]
    cell = np.where(topz >= 0, cell, VoxelType.AIR.value).astype(int)
    owner = np.take_along_axis(world.ownership, topc[:, :, None], axis=2)[:, :, 0]
    owner = np.where(topz >= 0, owner, -1).astype(int)

    ents: List[Dict] = []
    colors: Dict[int, list] = {}
    try:
        for c in sim.colonies:
            if not c.is_alive():
                continue
            colors[int(c.colony_id)] = [int(v) for v in c.color]
            mx, my, mz = int(c.maw.position[0]), int(c.maw.position[1]), int(c.maw.position[2])
            if mz <= zc:
                ents.append({"x": mx, "y": my, "key": "maw", "owner": int(c.colony_id)})
            for u in c.units:
                if int(u.position[2]) > zc:                 # peeled away above the cut
                    continue
                key = str(getattr(getattr(u, "unit_type", None), "name", "unit")).lower()
                ents.append({"x": int(u.position[0]), "y": int(u.position[1]),
                             "key": key, "owner": int(c.colony_id)})
        for b in getattr(sim, "fauna", None) or []:
            if int(b.position[2]) > zc:
                continue
            ents.append({"x": int(b.position[0]), "y": int(b.position[1]),
                         "key": f"beast:{getattr(b, 'species', 'beast')}", "owner": -1})
    except Exception:
        pass  # display feed is non-critical: a partial entity list beats a 500

    return {
        "w": int(w), "h": int(h), "d": int(d), "zmax": zc,
        "cell": cell.reshape(-1).tolist(),        # index = x*h + y
        "owner": owner.reshape(-1).tolist(),
        "ents": ents,
        "colors": {str(k): v for k, v in colors.items()},
        "step": int(sim.step_count),
    }


def build_voxels(sim: SandKingsSimulation, zmax: Optional[int] = None,
                 surface: bool = False, volume: bool = False) -> Dict:
    """SPEC_DASHBOARD DB11/DB13/DB14: the 3D volume for the isometric view (the top-down grid collapses z).

    Two shapes:
    - Full (default): exposed-face cull — only non-air, non-glass voxels with at least one AIR neighbour
      (6-connectivity, OOB = air) are emitted: the solid shell + tunnel linings, not the buried interior.
      ~20k solids -> ~8k cubes.
    - DB14 `surface=True`: a one-block-thick heightmap — just the TOP non-air voxel of each column, placed
      at its real height. A thin terrain skin that reads cleanly from a side angle (the Minecraft-landscape
      look), ~w*h cubes.

    Positions/type/owner ship as base64 uint8 arrays (all axes < 256); entities carry full (x,y,z), drawn
    OPAQUE. Pure read under the caller's lock. `zmax` peels the top layers in either shape."""
    import base64
    world = sim.world
    w, h, d = world.width, world.height, world.depth
    zc = (d - 1) if zmax is None else int(max(0, min(d - 1, zmax)))
    vox = world.voxels[:, :, :zc + 1]                                    # peel: recompute below zc
    air = vox == VoxelType.AIR.value
    if surface:
        # DB14: the top non-air, non-glass voxel per column, at its own height (a heightmap skin)
        solidcol = (~air) & (vox != VoxelType.GLASS.value)
        zar = np.arange(zc + 1)[None, None, :]
        topz = np.where(solidcol, zar, -1).max(axis=2)                   # (w,h) top solid z, -1 if none
        gx, gy = np.nonzero(topz >= 0)
        xs, ys, zs = gx, gy, topz[gx, gy]
    elif volume:
        # DB15: EVERY solid voxel (no exposed-face cull) — the translucent tile-planes stack across all
        # layers so density/aggregation shows THROUGH the surface (tunnels read as gaps).
        render = (~air) & (vox != VoxelType.GLASS.value)
        xs, ys, zs = np.nonzero(render)
    else:
        render = (~air) & (vox != VoxelType.GLASS.value)             # solids to show (drop the tank glass)
        ap = np.pad(air, 1, constant_values=True)                    # OOB = air, so the outer shell shows
        neigh = (ap[2:, 1:-1, 1:-1] | ap[:-2, 1:-1, 1:-1] |
                 ap[1:-1, 2:, 1:-1] | ap[1:-1, :-2, 1:-1] |
                 ap[1:-1, 1:-1, 2:] | ap[1:-1, 1:-1, :-2])
        exposed = render & neigh
        xs, ys, zs = np.nonzero(exposed)
    t = vox[xs, ys, zs].astype(np.uint8)
    own = world.ownership[xs, ys, zs]
    o = np.where(own >= 0, own, 255).astype(np.uint8)            # 255 = unowned

    def b64(a):
        return base64.b64encode(np.ascontiguousarray(a).tobytes()).decode("ascii")

    ents: List[Dict] = []
    colors: Dict[str, list] = {}
    try:
        for c in sim.colonies:
            if not c.is_alive():
                continue
            colors[str(int(c.colony_id))] = [int(v) for v in c.color]
            mp = c.maw.position
            if int(mp[2]) <= zc:
                ents.append({"x": int(mp[0]), "y": int(mp[1]), "z": int(mp[2]),
                             "key": "maw", "owner": int(c.colony_id)})
            for u in c.units:
                p = u.position
                if int(p[2]) > zc:
                    continue
                key = str(getattr(getattr(u, "unit_type", None), "name", "unit")).lower()
                ents.append({"x": int(p[0]), "y": int(p[1]), "z": int(p[2]),
                             "key": key, "owner": int(c.colony_id)})
        for b in getattr(sim, "fauna", None) or []:
            p = b.position
            if int(p[2]) > zc:
                continue
            ents.append({"x": int(p[0]), "y": int(p[1]), "z": int(p[2]),
                         "key": f"beast:{getattr(b, 'species', 'beast')}", "owner": -1})
    except Exception:
        pass

    return {
        "w": int(w), "h": int(h), "d": int(d), "zmax": int(zc), "n": int(xs.size),
        "xs": b64(xs.astype(np.uint8)), "ys": b64(ys.astype(np.uint8)),
        "zs": b64(zs.astype(np.uint8)), "t": b64(t), "o": b64(o),
        "palette": {str(k): list(v) for k, v in _PALETTE.items()},
        "colors": colors, "ents": ents, "step": int(sim.step_count),
    }


def _greedy_merge_2d(grid: np.ndarray) -> List[Tuple[int, int, int, int, int]]:
    """Classic greedy-meshing rectangle merge: a 2D grid of face-type ids (0 = no face here)
    collapses into axis-aligned rectangles of uniform type. Returns (u, v, uw, vh, type) quads
    in grid coordinates. Pure Python double loop -- the world is small enough (tens of thousands
    of cells) that this runs well under a second; if a future larger world makes this the
    bottleneck, cache the result and only recompute when the solid/air layout actually changes
    (a dirty flag), since the Blueprint/Cutaway mode is polled, not rendered every frame."""
    U, V = grid.shape
    visited = np.zeros((U, V), dtype=bool)
    quads: List[Tuple[int, int, int, int, int]] = []
    for u in range(U):
        for v in range(V):
            if visited[u, v] or grid[u, v] == 0:
                continue
            t = grid[u, v]
            vh = 1
            while v + vh < V and not visited[u, v + vh] and grid[u, v + vh] == t:
                vh += 1
            uw = 1
            while u + uw < U:
                seg_v = visited[u + uw, v:v + vh]
                seg_t = grid[u + uw, v:v + vh]
                if seg_t.shape[0] < vh or seg_v.any() or not np.all(seg_t == t):
                    break
                uw += 1
            visited[u:u + uw, v:v + vh] = True
            quads.append((int(u), int(v), int(uw), int(vh), int(t)))
    return quads


def build_voxel_mesh(sim: SandKingsSimulation, zmax: Optional[int] = None) -> Dict:
    """SPEC_DASHBOARD DB16 (Blueprint/Cutaway mode): a greedy-meshed, 4-layer isometric mesh,
    additive to (never replacing) DB13/DB14/DB15's /api/voxels shapes.

    Three geometry layers (a 4th, entities, is unaffected and reuses /api/voxels' ents list):
    - **ground_solid**: every exposed face of the solid mass EXCEPT the sky-facing cap (side
      walls, undersides, and underground chamber ceilings) — the continuous earth/rock body,
      merged into flat quads per face orientation so adjacent same-type voxels read as one
      shaded surface instead of a grid of small tiles.
    - **above_ground**: the sky-facing cap only (the topmost solid voxel of each column) — a
      separate merged layer so the actual ground level reads distinctly from underground walls.
    - **opening**: merged floor patches for underground/enclosed air cells resting on solid
      (tunnel and chamber floors) — the carved-out cavity space, typed by the solid it rests on.

    Each quad is `{layer, axis, sign, coord, u0, v0, uw, vh, ty}`: `axis` + `coord` place the
    quad's flat plane (e.g. axis='z', coord=5 -> the horizontal plane at height 5); `u0,v0,uw,vh`
    is the rectangle in the plane's two remaining axes (x,y for a z-plane; y,z for an x-plane;
    x,z for a y-plane); `ty` is the voxel type the quad represents (for palette-color lookup on
    the client, since this mode is flat-shaded, not textured)."""
    world = sim.world
    w, h, d = world.width, world.height, world.depth
    zc = (d - 1) if zmax is None else int(max(0, min(d - 1, zmax)))
    vox = world.voxels[:, :, :zc + 1]
    air = vox == VoxelType.AIR.value
    solid = (~air) & (vox != VoxelType.GLASS.value)

    zar = np.arange(zc + 1)[None, None, :]
    topz = np.where(solid, zar, -1).max(axis=2)          # (w,h) top solid z per column, -1 if none

    quads: List[Dict] = []

    def emit(layer, axis, sign, coord, u0, v0, uw, vh, ty):
        quads.append({"layer": layer, "axis": axis, "sign": sign, "coord": int(coord),
                      "u0": int(u0), "v0": int(v0), "uw": int(uw), "vh": int(vh), "ty": int(ty)})

    # --- Z-direction faces (top/bottom) -----------------------------------------------------
    for z in range(zc + 1):
        layer_slice = vox[:, :, z]
        solid_slice = solid[:, :, z]
        above_air = air[:, :, z + 1] if z + 1 <= zc else np.ones((w, h), dtype=bool)
        top_exposed = solid_slice & above_air
        if top_exposed.any():
            is_cap = top_exposed & (topz == z)                  # sky-facing -> above_ground
            is_ceiling = top_exposed & ~is_cap                  # underground ceiling -> ground_solid
            for mask, layer in ((is_cap, "above_ground"), (is_ceiling, "ground_solid")):
                if not mask.any():
                    continue
                grid = np.where(mask, layer_slice, 0)
                for (u0, v0, uw, vh, ty) in _greedy_merge_2d(grid):
                    emit(layer, "z", "+", z + 1, u0, v0, uw, vh, ty)
        below_air = air[:, :, z - 1] if z - 1 >= 0 else np.ones((w, h), dtype=bool)
        bottom_exposed = solid_slice & below_air
        if bottom_exposed.any():
            grid = np.where(bottom_exposed, layer_slice, 0)
            for (u0, v0, uw, vh, ty) in _greedy_merge_2d(grid):
                emit("ground_solid", "z", "-", z, u0, v0, uw, vh, ty)

    # --- X-direction faces (east/west walls) ------------------------------------------------
    for x in range(w):
        slab = vox[x, :, :]
        solid_slab = solid[x, :, :]
        east_air = air[x + 1, :, :] if x + 1 < w else np.ones((h, zc + 1), dtype=bool)
        east_exposed = solid_slab & east_air
        if east_exposed.any():
            grid = np.where(east_exposed, slab, 0)
            for (u0, v0, uw, vh, ty) in _greedy_merge_2d(grid):
                emit("ground_solid", "x", "+", x + 1, u0, v0, uw, vh, ty)
        west_air = air[x - 1, :, :] if x - 1 >= 0 else np.ones((h, zc + 1), dtype=bool)
        west_exposed = solid_slab & west_air
        if west_exposed.any():
            grid = np.where(west_exposed, slab, 0)
            for (u0, v0, uw, vh, ty) in _greedy_merge_2d(grid):
                emit("ground_solid", "x", "-", x, u0, v0, uw, vh, ty)

    # --- Y-direction faces (north/south walls) ----------------------------------------------
    for y in range(h):
        slab = vox[:, y, :]
        solid_slab = solid[:, y, :]
        north_air = air[:, y + 1, :] if y + 1 < h else np.ones((w, zc + 1), dtype=bool)
        north_exposed = solid_slab & north_air
        if north_exposed.any():
            grid = np.where(north_exposed, slab, 0)
            for (u0, v0, uw, vh, ty) in _greedy_merge_2d(grid):
                emit("ground_solid", "y", "+", y + 1, u0, v0, uw, vh, ty)
        south_air = air[:, y - 1, :] if y - 1 >= 0 else np.ones((w, zc + 1), dtype=bool)
        south_exposed = solid_slab & south_air
        if south_exposed.any():
            grid = np.where(south_exposed, slab, 0)
            for (u0, v0, uw, vh, ty) in _greedy_merge_2d(grid):
                emit("ground_solid", "y", "-", y, u0, v0, uw, vh, ty)

    # --- Underground openings: merged tunnel/chamber FLOOR patches --------------------------
    # An air cell resting on solid, at or below its own column's surface height (excludes the
    # open sky above bare terrain -- only genuinely enclosed/underground floors count).
    for z in range(1, zc + 1):
        floor_here = air[:, :, z] & solid[:, :, z - 1] & (z <= topz)
        if floor_here.any():
            grid = np.where(floor_here, vox[:, :, z - 1], 0)   # typed by the solid it rests on
            for (u0, v0, uw, vh, ty) in _greedy_merge_2d(grid):
                emit("opening", "z", "+", z, u0, v0, uw, vh, ty)

    return {
        "w": int(w), "h": int(h), "d": int(d), "zmax": int(zc),
        "n": len(quads), "quads": quads,
        "palette": {str(k): list(v) for k, v in _PALETTE.items()},
        "water_ty": int(VoxelType.WATER.value),
    }


class TerrariumRunner:
    """DB2: owns the sim + a background stepping thread behind one lock.

    Autosaves the whole terrarium every `save_every` steps when a
    `save_path` is set - the quasi-sentient beings persist themselves so
    a later run resumes them (the resume-by-default contract)."""

    def __init__(self, sim: SandKingsSimulation, sps: float = 6.0,
                 save_path: Optional[str] = None, save_every: int = 600):
        self.sim = sim
        self.lock = threading.Lock()
        self.sps = sps
        self.paused = False
        self.save_path = save_path
        self.save_every = save_every
        self._stop = False
        self._thread: Optional[threading.Thread] = None
        # U8: optional glyph-view mirror. The desktop window snapshots its
        # pygame surface into `glyph_png` only while `mirror` is on (a browser
        # toggle); the web /api/glyph.png serves the latest snapshot. Ref
        # swaps are atomic under the GIL, so no lock is needed for these.
        self.mirror = False
        self.glyph_png: Optional[bytes] = None

    def start(self):
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self):
        self._stop = True
        if self.save_path:
            self.save()

    def save(self):
        from sandkings import save_checkpoint
        with self.lock:
            try:
                save_checkpoint(self.sim, self.save_path)
            except Exception as exc:
                print(f"[keeper] save failed: {exc}")

    def _loop(self):
        while not self._stop:
            t0 = time.time()
            if not self.paused:
                self._step_once()
            delay = max(0.0, 1.0 / max(0.5, self.sps) - (time.time() - t0))
            time.sleep(delay)

    def _step_once(self):
        """One locked step + the autosave check. The single place stepping
        and periodic persistence happen (U1)."""
        with self.lock:
            self.sim.step()
        if (self.save_path and self.sim.step_count
                and self.sim.step_count % self.save_every == 0):
            self.save()

    def single_step(self):
        """U4: advance exactly one step while paused (the desktop S key)."""
        if self.paused:
            self._step_once()

    def step_owed(self, n: int) -> int:
        """U2: drive `n` steps synchronously (the standalone viewer loop's
        deterministic path). Returns the count stepped."""
        for _ in range(n):
            self._step_once()
        return n


def create_app(runner: TerrariumRunner, start_caster: bool = True):
    """Build the FastAPI app around a runner. Import-safe (no server)."""
    from fastapi import FastAPI
    from fastapi.responses import HTMLResponse, JSONResponse, Response
    from pydantic import BaseModel

    app = FastAPI(title="The Keeper's Console")

    # DB12: the live LLM saga — a CasterThread narrates each age into sim._llm_saga (fail-soft: if Ollama
    # is down the feed just stays empty; the game is unaffected). Exposed via build_state -> the Saga tab.
    # Started HERE (not dashboard.py's own __main__-only block) so `sandkings.py --live --web` — the
    # entrypoint most players actually use, which reaches create_app() via live_view.run_live() — gets a
    # live saga too. Gated on sim._llm_saga being absent so a second create_app() call (dashboard.py run
    # standalone) never starts a duplicate thread.
    if start_caster and getattr(runner.sim, '_llm_saga', None) is None:
        try:
            from collections import deque as _deque
            from saga_cast import CasterThread, DEFAULT_MODEL as _CASTER_MODEL
            runner.sim._llm_saga = _deque(maxlen=12)
            _caster = CasterThread(runner.sim, runner.sim._llm_saga, model=_CASTER_MODEL,
                                   interval=25.0, lock=runner.lock)
            _caster.start()
        except Exception:
            pass

    @app.middleware("http")
    async def _csp(request, call_next):  # DB1: no external resources
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data:; "
            "style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'")
        return response

    def _state():
        with runner.lock:
            return build_state(runner.sim)

    def _disarm_auto():
        runner.sim.keeper_auto = False

    class FoodBody(BaseModel):
        x: int
        y: int

    class SpeciesBody(BaseModel):
        species: str
        x: Optional[int] = None   # click-to-place: rain the pack on this cell (else a random edge)
        y: Optional[int] = None

    class ToppleBody(BaseModel):
        x: int
        y: int

    class BlockBody(BaseModel):        # DB13: single-voxel break/place (Minecraft loop)
        x: int
        y: int
        z: int
        kind: Optional[str] = None     # place only; the block type off KEEPER_BLOCKS

    class DroughtBody(BaseModel):
        on: bool

    class TempBody(BaseModel):
        dir: str  # 'heat' | 'cold'

    class WaterBody(BaseModel):
        x: Optional[int] = None
        y: Optional[int] = None
        big: bool = False

    class SeedBody(BaseModel):
        x: Optional[int] = None
        y: Optional[int] = None

    class PanelBody(BaseModel):
        water: Optional[float] = None  # reservoir set point 0..1
        sun: Optional[float] = None    # daylight hours

    class MaterialBody(BaseModel):
        kind: str
        x: Optional[int] = None
        y: Optional[int] = None

    class SpeakBody(BaseModel):
        colony_id: int

    class OpenDoorBody(BaseModel):
        colony_id: int

    class ConverseBody(BaseModel):
        colony_id: int
        text: str

    class ControlBody(BaseModel):
        paused: Optional[bool] = None
        sps: Optional[float] = None
        mirror: Optional[bool] = None

    class StepBody(BaseModel):
        n: int = 1

    class EconomyBody(BaseModel):
        on: bool

    @app.get("/", response_class=HTMLResponse)
    def index():
        return CONSOLE_HTML

    @app.get("/api/glyph.png")
    def glyph():
        # U8: the latest desktop glyph-view snapshot (empty until the window
        # is running with mirror on). 204 when there is nothing to show.
        png = runner.glyph_png
        if not png:
            return Response(status_code=204)
        return Response(content=png, media_type="image/png")

    @app.get("/api/state")
    def state():
        return JSONResponse(_state())

    @app.get("/api/frame.png")
    def frame():
        with runner.lock:
            png = render_frame_png(runner.sim)
        return Response(content=png, media_type="image/png")

    @app.get("/api/grid")
    def grid(zmax: Optional[int] = None):
        # SPEC_DASHBOARD: the browser's own tile renderer feed (ints, not a PNG mirror); zmax peels z-layers
        with runner.lock:
            return JSONResponse(build_grid(runner.sim, zmax=zmax))

    @app.get("/api/atlas.png")
    def atlas():
        # DB10: the CC0 Kenney tile atlas (static; served from 'self'). 204 if absent -> client uses emoji.
        if not ATLAS_PNG:
            return Response(status_code=204)
        return Response(content=ATLAS_PNG, media_type="image/png",
                        headers={"Cache-Control": "max-age=86400"})

    @app.get("/api/voxels")
    def voxels(zmax: Optional[int] = None, surface: bool = False, volume: bool = False):
        # DB11/DB13/DB14/DB15: iso 3D data; zmax peels, surface=heightmap skin, volume=all solid voxels
        with runner.lock:
            return JSONResponse(build_voxels(runner.sim, zmax=zmax, surface=surface, volume=volume))

    @app.get("/api/voxel_mesh")
    def voxel_mesh(zmax: Optional[int] = None):
        # DB16: greedy-meshed Blueprint/Cutaway mode -- additive, does not replace /api/voxels
        with runner.lock:
            return JSONResponse(build_voxel_mesh(runner.sim, zmax=zmax))

    @app.get("/api/three.js")
    def threejs():
        # DB11: Three.js vendored locally (the DB1 CSP forbids CDN scripts; served from 'self')
        if not THREE_JS:
            return Response(status_code=204)
        return Response(content=THREE_JS, media_type="application/javascript",
                        headers={"Cache-Control": "max-age=86400"})

    @app.get("/api/telemetry")
    def telemetry():
        # TL4: the free Dwarf-Therapist-style stat feed, per colony
        with runner.lock:
            tel = runner.sim._telemetry()
            data = {c.colony_id: tel.history(c.colony_id)
                    for c in runner.sim.colonies}
        return JSONResponse(data)

    @app.get("/api/ledger")
    def ledger():
        # CU4: lifetime grains produced by each house (the bloodline economy)
        with runner.lock:
            return JSONResponse({
                "grains_minted": round(float(getattr(
                    runner.sim, 'grains_minted', 0.0)), 1),
                "houses": {h: round(float(g), 1) for h, g
                           in (getattr(runner.sim, 'house_grains', {}) or {}).items()},
            })

    @app.post("/api/keeper/food")
    def food(body: FoodBody):
        with runner.lock:
            _disarm_auto()
            w, h = runner.sim.world.width, runner.sim.world.height
            runner.sim.keeper_drop_food(max(0, min(w - 1, body.x)),
                                        max(0, min(h - 1, body.y)))
            return build_state(runner.sim)

    @app.post("/api/keeper/release")
    def release(body: SpeciesBody):
        if body.species not in GARAGE_SPECIES:
            return JSONResponse({"error": "unknown species"}, status_code=400)
        with runner.lock:
            _disarm_auto()
            runner.sim.keeper_release(body.species, x=body.x, y=body.y)
            return build_state(runner.sim)

    @app.post("/api/keeper/topple")
    def topple(body: ToppleBody):
        # SPEC_DASHBOARD: knock a tower/dune down to the surrounding ground (terrain edit)
        with runner.lock:
            _disarm_auto()
            w, h = runner.sim.world.width, runner.sim.world.height
            runner.sim.keeper_topple(max(1, min(w - 2, body.x)),
                                     max(1, min(h - 2, body.y)))
            return build_state(runner.sim)

    @app.post("/api/keeper/break")
    def break_block(body: BlockBody):
        # DB13: the Minecraft break — knock a single voxel out
        with runner.lock:
            _disarm_auto()
            runner.sim.keeper_break_block(body.x, body.y, body.z)
            return build_state(runner.sim)

    @app.post("/api/keeper/place")
    def place_block(body: BlockBody):
        # DB13: the Minecraft place — set a single AIR voxel to a whitelisted block
        with runner.lock:
            _disarm_auto()
            runner.sim.keeper_place_block(body.x, body.y, body.z, body.kind or 'sand')
            return build_state(runner.sim)

    @app.post("/api/keeper/cat")
    def cat():
        with runner.lock:
            _disarm_auto()
            runner.sim.keeper_release_cat()
            return build_state(runner.sim)

    @app.post("/api/keeper/gift")
    def gift(kind: Optional[str] = None):
        with runner.lock:
            _disarm_auto()
            runner.sim.keeper_gift(kind=kind)
            return build_state(runner.sim)

    @app.post("/api/keeper/opendoor")
    def opendoor(body: OpenDoorBody):
        with runner.lock:
            _disarm_auto()
            colony = runner.sim._colony_by_id(body.colony_id)
            if colony is not None:
                runner.sim.keeper_open_door(colony)
            return build_state(runner.sim)

    @app.post("/api/keeper/drought")
    def drought(body: DroughtBody):
        with runner.lock:
            _disarm_auto()
            runner.sim.keeper_drought(body.on)
            return build_state(runner.sim)

    @app.post("/api/keeper/economy")
    def economy(body: EconomyBody):
        import sandkings
        with runner.lock:
            if body.on:
                sandkings.BARGAIN_ENABLED = True
                sandkings.WAGE_ENABLED = True
                sandkings.CAPTURE_CHANCE = sandkings.BARGAIN_CAPTURE_CHANCE
                runner.sim.bargain_enabled = True
            else:
                sandkings.BARGAIN_ENABLED = False
                sandkings.WAGE_ENABLED = False
                sandkings.CAPTURE_CHANCE = 0.0
                runner.sim.bargain_enabled = False
            return build_state(runner.sim)

    @app.post("/api/keeper/temp")
    def temp(body: TempBody):
        # AR3: the arena temperature (uncomfortable, not lethal)
        if body.dir not in ("heat", "cold"):
            return JSONResponse({"error": "dir must be heat|cold"},
                                status_code=400)
        with runner.lock:
            _disarm_auto()
            runner.sim.keeper_temperature(body.dir)
            return build_state(runner.sim)

    @app.post("/api/keeper/material")
    def material(body: MaterialBody):
        with runner.lock:
            _disarm_auto()
            w, h = runner.sim.world.width, runner.sim.world.height
            x = w // 2 if body.x is None else max(1, min(w - 2, body.x))
            y = h // 2 if body.y is None else max(1, min(h - 2, body.y))
            runner.sim.keeper_material(body.kind, x, y)
            return build_state(runner.sim)

    @app.post("/api/keeper/ignite")
    def ignite(body: WaterBody):  # reuses {x,y}; big ignored
        with runner.lock:
            _disarm_auto()
            w, h = runner.sim.world.width, runner.sim.world.height
            x = w // 2 if body.x is None else max(1, min(w - 2, body.x))
            y = h // 2 if body.y is None else max(1, min(h - 2, body.y))
            runner.sim.keeper_ignite(x, y)
            return build_state(runner.sim)

    @app.post("/api/keeper/water")
    def water(body: WaterBody):
        with runner.lock:
            _disarm_auto()
            w, h = runner.sim.world.width, runner.sim.world.height
            x = w // 2 if body.x is None else max(1, min(w - 2, body.x))
            y = h // 2 if body.y is None else max(1, min(h - 2, body.y))
            runner.sim.keeper_water(x, y, big=body.big)
            return build_state(runner.sim)

    @app.post("/api/keeper/seed")
    def seed(body: SeedBody):
        with runner.lock:
            _disarm_auto()
            w, h = runner.sim.world.width, runner.sim.world.height
            x = w // 2 if body.x is None else max(1, min(w - 2, body.x))
            y = h // 2 if body.y is None else max(1, min(h - 2, body.y))
            runner.sim.keeper_seed(x, y)
            return build_state(runner.sim)

    @app.post("/api/keeper/panel")
    def panel(body: PanelBody):
        # BI2: the diffuser panel behind the glass - NOT auto-disarming and
        # not hand-gated (it works even when the terrarium has bound the god)
        with runner.lock:
            if body.water is not None:
                runner.sim.keeper_set_water(body.water)
            if body.sun is not None:
                runner.sim.keeper_set_sun(body.sun)
            return build_state(runner.sim)

    @app.post("/api/keeper/speak")
    def speak(body: SpeakBody):
        with runner.lock:
            _disarm_auto()
            colony = runner.sim._colony_by_id(body.colony_id)
            heard = False
            if colony is not None and colony.units:
                heard = runner.sim.keeper_speak(colony.units[0])
            result = build_state(runner.sim)
            result["heard"] = heard
            return result

    @app.post("/api/converse")
    def converse(body: ConverseBody):
        # DL4: two-way dialogue over the shared embedding space
        with runner.lock:
            _disarm_auto()
            return runner.sim.converse(body.colony_id, body.text[:200])

    @app.post("/api/control")
    def control(body: ControlBody):
        if body.paused is not None:
            runner.paused = body.paused
        if body.sps is not None:
            runner.sps = max(0.5, min(60.0, body.sps))
        if body.mirror is not None:
            runner.mirror = bool(body.mirror)  # U8: glyph-view mirror toggle
        return {"paused": runner.paused, "sps": runner.sps,
                "mirror": runner.mirror}

    @app.post("/api/step")
    def step_n(body: StepBody):
        # PK2: deterministic advance for the play kit / headless testing.
        # Localhost only; it just drives the sim this runner already owns.
        n = max(1, min(500, int(body.n)))
        runner.step_owed(n)
        return _state()

    return app


# ---- the frontend (DB6): one inlined, self-contained page ----
CONSOLE_HTML = r"""<!doctype html><html lang="en"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>The Keeper's Console</title>
<style>
:root{
  --bg:#0c0d10; --panel:#14161c; --panel-2:#1b1e26; --line:#2a2e39;
  --ink:#e7e3d6; --dim:#9aa0ac; --sand:#c2b280; --glass:#5fb39a;
  --gold:#f2c14e; --wrath:#e0554e; --war:#e08a3c; --breach:#7aa2ff;
  --sp:8px; --r:10px;
  --mono:"SFMono-Regular",Consolas,"Liberation Mono",Menlo,monospace;
}
*{box-sizing:border-box}
body{margin:0;background:radial-gradient(1200px 600px at 50% -10%,#15171d,#0c0d10);
  color:var(--ink);font-family:var(--mono);font-size:14px;line-height:1.45;
  -webkit-font-smoothing:antialiased}
h1,h2,h3{margin:0;font-weight:600;letter-spacing:.02em}
.wrap{max-width:1500px;margin:0 auto;padding:calc(var(--sp)*2)}
header.top{display:flex;align-items:baseline;gap:calc(var(--sp)*2);
  flex-wrap:wrap;padding-bottom:var(--sp);border-bottom:1px solid var(--line)}
header.top h1{font-size:18px;color:var(--sand)}
header.top h1 .sub{color:var(--dim);font-weight:400;font-size:12px}
.chips{display:flex;gap:var(--sp);flex-wrap:wrap;margin-left:auto}
.chip{background:var(--panel);border:1px solid var(--line);border-radius:99px;
  padding:2px 10px;font-size:12px;color:var(--dim)}
.chip b{color:var(--ink);font-weight:600}
.chip.warn{border-color:var(--wrath);color:var(--wrath)}
.chip.wx{border-color:var(--glass);color:var(--glass)}
main{display:grid;grid-template-columns:2.5fr 1fr;gap:calc(var(--sp)*2);
  margin-top:calc(var(--sp)*2)}
@media(max-width:820px){main{grid-template-columns:1fr}}
.stage{background:var(--panel);border:1px solid var(--line);border-radius:var(--r);
  padding:var(--sp);position:relative;overflow:hidden}
.stage img{display:block;width:100%;image-rendering:pixelated;border-radius:6px;
  cursor:crosshair}
.stage .hint{position:absolute;left:12px;bottom:10px;font-size:11px;color:var(--dim);
  background:rgba(12,13,16,.7);padding:2px 8px;border-radius:6px}
.rail{display:flex;flex-direction:column;gap:var(--sp)}
.card{background:var(--panel);border:1px solid var(--line);border-radius:var(--r);
  padding:calc(var(--sp)*1.5);cursor:pointer;transition:border-color .15s}
.card:hover{border-color:var(--sand)}
.card.sel{border-color:var(--gold);box-shadow:0 0 0 1px var(--gold) inset}
.card.dead{opacity:.45}
.card .name{display:flex;align-items:center;gap:var(--sp);font-size:14px}
.dot{width:9px;height:9px;border-radius:99px;background:var(--dim);flex:none}
.dot.reverent{background:var(--gold);box-shadow:0 0 8px var(--gold)}
.dot.wrathful{background:var(--wrath);box-shadow:0 0 8px var(--wrath)}
.badge{font-size:10px;padding:1px 6px;border-radius:99px;border:1px solid;margin-left:4px}
.badge.war{color:var(--war);border-color:var(--war)}
.badge.breach{color:var(--breach);border-color:var(--breach)}
.card .stats{display:flex;gap:calc(var(--sp)*1.5);color:var(--dim);font-size:12px;
  margin-top:6px;flex-wrap:wrap}
.card .stats b{color:var(--ink)}
.card .mood{color:var(--sand);font-size:12px;margin-top:4px;font-style:italic}
.card .says{color:var(--breach);font-size:12px;margin-top:6px}
.speak{margin-top:var(--sp);display:flex;gap:6px}
.speak input{flex:1;background:var(--bg);border:1px solid var(--line);color:var(--ink);
  border-radius:6px;padding:6px 8px;font-family:var(--mono);font-size:12px}
.speak button{background:var(--breach);border:none;color:#0b1020;font-weight:600;
  border-radius:6px;padding:0 12px;cursor:pointer}
.saga{margin-top:calc(var(--sp)*2);background:var(--panel);border:1px solid var(--line);
  border-radius:var(--r);padding:calc(var(--sp)*1.5)}
.saga h3{font-size:12px;color:var(--dim);text-transform:uppercase;letter-spacing:.08em;
  margin-bottom:6px}
.saga .line{font-size:12.5px;color:var(--ink);padding:2px 0;border-bottom:1px dotted var(--line)}
.saga .line:last-child{border-bottom:0}
.console{position:sticky;bottom:0;margin-top:calc(var(--sp)*2);
  background:linear-gradient(180deg,transparent,var(--bg) 30%);padding-top:var(--sp)}
.console .bar{background:var(--panel-2);border:1px solid var(--line);border-radius:var(--r);
  padding:var(--sp);display:flex;gap:calc(var(--sp)*2);flex-wrap:wrap;align-items:center}
.grp{display:flex;gap:6px;align-items:center}
.grp .lab{font-size:10px;color:var(--dim);text-transform:uppercase;letter-spacing:.08em;
  margin-right:2px}
button.act{background:var(--panel);border:1px solid var(--line);color:var(--ink);
  border-radius:8px;padding:7px 11px;font-family:var(--mono);font-size:12.5px;cursor:pointer;
  transition:all .12s}
button.act:hover{border-color:var(--sand);color:#fff;transform:translateY(-1px)}
button.act.gold{border-color:var(--gold);color:var(--gold)}
button.act.wrath{border-color:var(--wrath);color:var(--wrath)}
button.act.breach{border-color:var(--breach);color:var(--breach)}
.toast{position:fixed;left:50%;bottom:22px;transform:translateX(-50%) translateY(20px);
  background:var(--sand);color:#1a1710;font-weight:600;padding:8px 16px;border-radius:99px;
  opacity:0;transition:all .2s;pointer-events:none;font-size:13px}
.toast.show{opacity:1;transform:translateX(-50%) translateY(0)}
/* --- web-native tile map + tabs + tool palette (SPEC_DASHBOARD) --- */
.tabs{display:flex;gap:6px;margin:calc(var(--sp)*1.5) 0 0}
.tabs button{background:var(--panel);border:1px solid var(--line);color:var(--dim);
  border-radius:8px 8px 0 0;padding:7px 16px;font-family:var(--mono);font-size:12.5px;cursor:pointer}
.tabs button.on{color:var(--sand);border-color:var(--sand);border-bottom-color:var(--panel);
  background:var(--panel-2)}
.tabpage{display:none}
.tabpage.on{display:block}
#map{display:block;width:100%;image-rendering:pixelated;border-radius:6px;background:#0c0d10;
  cursor:crosshair;touch-action:none}
.palette{display:flex;gap:6px;flex-wrap:wrap;margin-bottom:var(--sp);align-items:center}
.palette .lab{font-size:10px;color:var(--dim);text-transform:uppercase;letter-spacing:.08em}
.tool{background:var(--panel);border:1px solid var(--line);color:var(--ink);border-radius:8px;
  padding:6px 10px;font-family:var(--mono);font-size:12.5px;cursor:pointer;transition:all .12s}
.tool:hover{border-color:var(--sand)}
.tool.on{border-color:var(--gold);color:var(--gold);box-shadow:0 0 0 1px var(--gold) inset}
.tool.danger.on{border-color:var(--wrath);color:var(--wrath);box-shadow:0 0 0 1px var(--wrath) inset}
.tool.gold{border-color:var(--gold);color:var(--gold)}
.tool.wrath{border-color:var(--wrath);color:var(--wrath)}
#globalStrip{display:flex;gap:6px;flex-wrap:wrap;align-items:center;padding:6px 14px;
  border-bottom:1px solid var(--line);background:var(--panel)}
#globalStrip .lab{font-size:10px;color:var(--dim);text-transform:uppercase;letter-spacing:.08em;margin-right:2px}
#isoHud{position:absolute;z-index:5;left:14px;bottom:14px;font-size:11px;color:var(--dim);
  background:rgba(12,13,16,.72);padding:3px 10px;border-radius:6px;pointer-events:none}
#isoLegend{position:absolute;z-index:5;right:14px;top:12px;font-size:11.5px;color:var(--ink);
  background:rgba(12,13,16,.8);padding:8px 12px;border-radius:6px;pointer-events:none;line-height:1.7;
  border:1px solid var(--line)}
#isoContainer{position:relative}
#isoContainer canvas{display:block}
</style></head><body><div class="wrap">
<header class="top">
  <h1>THE KEEPER'S CONSOLE <span class="sub">— a terrarium in a dark garage</span></h1>
  <div class="chips" id="chips"></div>
</header>
<div id="globalStrip">
  <span class="lab">Keeper</span>
  <button class="tool" id="pauseBtn" onclick="togglePause()">Pause</button>
  <button class="tool" id="mirrorBtn" onclick="toggleMirror()">Mirror View</button>
  <button class="tool" id="econBtn" onclick="toggleEconomy()">Economy: Off</button>
  <button class="tool" id="droughtBtn" onclick="toggleDrought()">Withhold</button>
  <button class="tool" onclick="panel('water',-0.1)">Water −</button>
  <button class="tool" onclick="panel('water',0.1)">Water +</button>
  <button class="tool" onclick="panel('sun',-2)">Sun −</button>
  <button class="tool" onclick="panel('sun',2)">Sun +</button>
</div>
<div class="tabs">
  <button id="tabWorld" class="on" onclick="showTab('world')">Terrarium</button>
  <button id="tabIso" onclick="showTab('iso')">Isometric</button>
  <button id="tabSaga" onclick="showTab('saga')">Saga</button>
</div>
<div id="pageWorld" class="tabpage on">
<main>
  <div class="stage">
    <div class="palette" id="palette"><span class="lab">Tool</span></div>
    <div class="palette" id="depthCtl"><span class="lab">Depth</span>
      <input type="range" id="zslider" min="0" max="1" value="1" step="1" style="flex:1;max-width:320px">
      <span id="zlabel" style="color:var(--dim);font-size:11px;min-width:64px">surface</span></div>
    <canvas id="map" width="640" height="640"></canvas>
    <div class="hint">pick a tool, then click a cell — drag to paint a swath · Depth peels layers to reveal tunnels</div>
    <img id="glyph" alt="glyph view" style="display:none;max-width:100%;margin-top:8px;
         image-rendering:pixelated;border:1px solid var(--line)">
  </div>
  <div class="rail" id="rail"></div>
</main>
</div>
<div id="pageIso" class="tabpage">
  <div class="stage" style="padding:0">
    <div id="isoHud">drag to orbit · scroll to zoom · double-click reset — pick a 3D tool to break/place blocks</div>
    <div id="isoLegend"></div>
    <div class="palette" id="isoTools"><span class="lab">3D</span></div>
    <div class="palette"><span class="lab">Depth</span>
      <input type="range" id="izslider" min="0" max="1" value="1" step="1" style="flex:1;max-width:320px">
      <span id="izlabel" style="color:var(--dim);font-size:11px;min-width:64px">full</span></div>
    <div id="isoContainer" style="width:100%;height:64vh;position:relative;border-radius:6px;overflow:hidden;background:#0a0b0f"></div>
  </div>
</div>
<div id="pageSaga" class="tabpage">
<div class="saga"><h3>The Saga</h3><div id="saga"></div></div>
</div>
<div class="toast" id="toast"></div>
</div>
<script src="/api/three.js"></script>
<script>
let state=null, selected=null, paused=false, drought=false, replies={};
function flash(msg){const t=document.getElementById('toast');t.textContent=msg;
  t.classList.add('show');clearTimeout(t._t);t._t=setTimeout(()=>t.classList.remove('show'),1400);}
async function post(url,body){
  const r=await fetch(url,{method:'POST',headers:{'Content-Type':'application/json'},
    body:body?JSON.stringify(body):null});
  if(r.ok){state=await r.json();render();flash('the hand moves');}return r;}
function openDoor(){if(selected==null){flash('select a house first');return;}post('/api/keeper/opendoor',{colony_id:selected});}
function panel(which,delta){if(!state)return;
  const cur=which==='water'?state.water_target:state.sun_hours;
  post('/api/keeper/panel',{[which]:cur+delta});}
function toggleDrought(){drought=!drought;post('/api/keeper/drought',{on:drought});}
function toggleEconomy(){post('/api/keeper/economy',{on:!(state&&state.economy_on)});}
function togglePause(){paused=!paused;fetch('/api/control',{method:'POST',
  headers:{'Content-Type':'application/json'},body:JSON.stringify({paused})});
  document.getElementById('pauseBtn').textContent=paused?'Resume':'Pause';}
async function converse(id,inp){const box=document.getElementById(inp);
  const text=box?box.value:'';if(!text)return;
  const r=await fetch('/api/converse',{method:'POST',
    headers:{'Content-Type':'application/json'},
    body:JSON.stringify({colony_id:id,text})});
  if(r.ok){const d=await r.json();
    if(d.understood){replies[id]=d.reply;flash('it answers: '+d.reply);}
    else{flash('the words fall as noise');}render();}
  if(box)box.value='';}
let mirror=false, mirrorTimer=null, mirrorWarned=false;
function toggleMirror(){
  mirror=!mirror;mirrorWarned=false;
  fetch('/api/control',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({mirror})});
  document.getElementById('mirrorBtn').textContent=mirror?'Hide View':'Mirror View';
  const img=document.getElementById('glyph');
  if(mirror){img.style.display='';
    if(!mirrorTimer)mirrorTimer=setInterval(()=>{img.src='/api/glyph.png?t='+Date.now();},1200);}
  else{if(mirrorTimer){clearInterval(mirrorTimer);mirrorTimer=null;}img.style.display='none';}}
document.getElementById('glyph').onerror=()=>{if(mirror&&!mirrorWarned){
  mirrorWarned=true;flash('no glyph view yet — is the desktop window running?');}};
function attClass(a){return a==='reverent'?'reverent':a==='wrathful'?'wrathful':'';}
function sentWord(s,att){if(att==='wrathful'||s<0.33)return'hateful';
  if(s>0.66&&att==='reverent')return'devout';return'wary';}
function sentColor(s){return s<0.33?'#e0554e':s>0.66?'#f2c14e':'#9aa0ac';}
function render(){
  if(!state)return; drought=state.drought;
  document.getElementById('droughtBtn').textContent=drought?'Relent':'Withhold';
  document.getElementById('econBtn').textContent=(state.economy_on?'Economy: On':'Economy: Off');
  const _given = (state.keeper&&state.keeper.gifts_given)||[];
  const _ladder = ['abacus','watch','calculator','pi'];
  const _ids = {abacus:'gift_abacus',watch:'gift_watch',calculator:'gift_calculator',pi:'gift_pi'};
  const _unlock = {abacus:1,watch:3,calculator:7,pi:15};
  const _names = {abacus:'Abacus',watch:'Watch',calculator:'Calculator',pi:'Raspberry Pi'};
  _ladder.forEach(function(k){
    // the tool now lives on BOTH the 2D palette (dataset.id) and the Iso drop palette
    // (dataset.key='drop:'+id) -- gate every instance the same way.
    const els=document.querySelectorAll('[data-id="'+_ids[k]+'"], [data-key="drop:'+_ids[k]+'"]');
    if(!els.length)return;
    const claimed = _given.indexOf(k)>=0;
    const locked = (state.year||0) < _unlock[k];
    els.forEach(function(b){
      b.disabled = claimed;
      b.title = claimed ? _names[k]+': already given'
        : (locked ? (_names[k]+': unlocks year '+_unlock[k]) : (_names[k]+': available'));
      b.style.opacity = (claimed||locked) ? 0.5 : 1.0;
    });
  });
  const c=document.getElementById('chips');
  c.innerHTML=`<span class="chip"><b>Year ${state.year}</b> · ${state.season}</span>`+
    `<span class="chip">dole <b>${state.dole_pct}%</b></span>`+
    `<span class="chip">step <b>${state.step}</b></span>`+
    `<span class="chip">water <b>${Math.round(state.water_level*100)}%</b> · sun <b>${state.sun_hours}h</b></span>`+
    (state.grains_minted?`<span class="chip"><b>${state.grains_minted}</b> grains</span>`:'')+
    (state.drought?`<span class="chip warn">DROUGHT</span>`:'')+
    (state.keeper_bound?`<span class="chip warn">BOUND · House ${state.keeper_bound_by}</span>`
      :(state.keeper_influence_word?`<span class="chip warn">you feel ${state.keeper_influence_word}</span>`:''))+
    state.weather.map(w=>`<span class="chip wx">${w}</span>`).join('');
  // Preserve a focused chat input across the full re-render. The rail is rebuilt
  // on every state poll (innerHTML=''), which destroys the <input> and steals
  // focus — so clicking into "say something..." deselected a beat later. Capture
  // the focused say-input's id/value/caret now and restore it after the rebuild.
  const _act=document.activeElement;
  let _focus=null;
  if(_act&&_act.tagName==='INPUT'&&_act.id&&_act.id.indexOf('say')===0){
    _focus={id:_act.id,val:_act.value,ss:_act.selectionStart,se:_act.selectionEnd};
  }
  const rail=document.getElementById('rail');rail.innerHTML='';
  state.colonies.forEach(col=>{
    const d=document.createElement('div');
    d.className='card'+(col.alive?'':' dead')+(selected===col.id?' sel':'');
    d.onclick=(ev)=>{if(ev.target.tagName==='INPUT'||ev.target.tagName==='BUTTON')return;
      selected=selected===col.id?null:col.id;render();};
    let stageName=col.stage>=3?'SHADE':col.stage>=2?'new breed':'';
    let badges=(col.at_war?'<span class="badge war">war</span>':'')+
      (stageName?`<span class="badge breach">${stageName}</span>`:'')+(col.enlightened?'<span class="badge breach">enlightened</span>':'');  // EN9
    let inner=`<div class="name"><span class="dot ${attClass(col.attitude)}"></span>`+
      `<b>${col.house}</b>${badges}`+
      (col.augment?`<span class="badge breach">mem+${col.augment}</span>`:'')+
      `</div>`+
      `<div class="stats"><span>pop <b>${col.pop}</b></span>`+
      `<span>food <b>${col.food}</b></span><span>maw <b>${col.maw_hp}%</b></span>`+
      `<span>gen <b>${col.generation}</b></span>`+
      (col.currency?`<span>grains <b>${col.currency}</b></span>`:'')+
      (col.thralls_out||col.thralls_in?`<span>thralls <b>${col.thralls_out}↓/${col.thralls_in}↑</b></span>`:'')+
      (col.confidence!==undefined?`<span>disp <b>${col.confidence>0.62?'bold':col.confidence<0.38?'timid':'steady'}${col.favoritism>0.15?' ♥':col.favoritism<-0.15?' ✗':''}${col.agitation>0.3?' ⚡':''}</b></span>`:'')+
      (col.aware
        ? `<span>toward you <b style="color:${sentColor(col.sentiment)}">${sentWord(col.sentiment,col.attitude)}</b></span>`
        : `<span>feels <b>${col.nature_mood||'—'}</b> <i style="opacity:.6">(unexplained forces)</i></span>`)+`</div>`+
      (col.alive?`<div class="mood">${col.mood}</div>`:'');
    if(col.techs&&col.techs.length)inner+=`<div class="mood">tech: ${col.techs.map(t=>col.tech_xp&&col.tech_xp[t]!=null?`${t} ${Math.round(col.tech_xp[t]*100)}%`:t).join(', ')}</div>`;
    if(col.crafted&&col.crafted.length)inner+=`<div class="mood">crafted: ${col.crafted.join(', ')}</div>`;
    if(col.breached&&col.utterance)inner+=`<div class="says">says: "${col.utterance}"</div>`;
    if(selected===col.id&&col.breached&&col.alive){
      inner+=`<div class="speak"><input id="say${col.id}" placeholder="say something to House ${col.house}..." onkeydown="if(event.key==='Enter')converse(${col.id},'say${col.id}')">`+
        `<button onclick="converse(${col.id},'say${col.id}')">Say</button></div>`;
      if(replies[col.id])inner+=`<div class="says">House ${col.house}: "${replies[col.id]}"</div>`;}
    else if(selected===col.id&&!col.breached&&col.alive){
      inner+=`<div class="speak"><input id="say${col.id}" placeholder="(House ${col.house} is not yet awakened)" onkeydown="if(event.key==='Enter')converse(${col.id},'say${col.id}')">`+
        `<button onclick="converse(${col.id},'say${col.id}')">Say</button></div>`+
        `<button class="tool wrath" style="margin-top:4px" onclick="openDoor()">Open the Door</button>`;}
    d.innerHTML=inner;rail.appendChild(d);});
  if(_focus){                          // restore the chat input the rebuild just replaced
    const _r=document.getElementById(_focus.id);
    if(_r){_r.value=_focus.val;_r.focus();
      try{_r.setSelectionRange(_focus.ss,_focus.se);}catch(e){}}
  }
  const llm=(state.saga_llm||[]).slice().reverse();
  let sagaHtml='';
  if(llm.length){
    sagaHtml+='<div style="font-size:11px;color:var(--dim);text-transform:uppercase;letter-spacing:.08em;margin-bottom:6px">Chronicler (live LLM)</div>';
    sagaHtml+=llm.map(function(a){return '<div class="line" style="padding:8px 0;color:var(--ink)">'+
      '<span style="color:var(--sand)">Year '+a.year+' · '+a.season+' (step '+a.step+')</span><br>'+
      a.text+'</div>';}).join('');
    sagaHtml+='<div style="font-size:11px;color:var(--dim);text-transform:uppercase;letter-spacing:.08em;margin:12px 0 6px">Chronicle (events)</div>';
  }else{
    sagaHtml+='<div class="line" style="color:var(--dim)">The chronicler is composing the first age… (needs Ollama; ~25s per age)</div>';
  }
  sagaHtml+=state.saga.slice().reverse().map(function(l){return '<div class="line">'+l+'</div>';}).join('');
  document.getElementById('saga').innerHTML=sagaHtml;

  // Economy panel: bargain modes, contracts, status
  const econ=document.createElement('div');
  econ.className='saga';
  let econHtml='<h3>Economy</h3>';
  if(!state.economy_on){econHtml+='<div class="line" style="color:var(--dim)">— off —</div>';}
  else{
    if(state.bargain_modes&&state.bargain_modes.length){
      econHtml+='<div class="line" style="font-size:12px;margin-bottom:4px"><b>Bargains</b></div>';
      state.bargain_modes.forEach(bm=>{
        const mode_colors={'wage':'#f2c14e','subjugate':'#e0554e','annihilate':'#ff5555'};
        const col_a=state.colonies.find(c=>c.id===bm.a);const col_b=state.colonies.find(c=>c.id===bm.b);
        const arrow=bm.mode==='wage'?'→':bm.mode==='subjugate'?'⊳':bm.mode==='annihilate'?'✗':'?';
        const col=mode_colors[bm.mode]||'#9aa0ac';
        econHtml+=`<div class="line" style="font-size:11px;color:${col}">${col_a?col_a.house:'C'+bm.a} ${arrow} ${col_b?col_b.house:'C'+bm.b}</div>`;
      });
    }
    if(state.contracts&&state.contracts.length){
      econHtml+='<div class="line" style="font-size:12px;margin:6px 0 4px 0"><b>Contracts</b></div>';
      state.contracts.forEach(ct=>{
        const buyer=state.colonies.find(c=>c.id===ct.buyer);const seller=state.colonies.find(c=>c.id===ct.seller);
        const bname=buyer?buyer.house:'C'+ct.buyer;const sname=seller?seller.house:'C'+ct.seller;
        econHtml+=`<div class="line" style="font-size:11px">${ct.kind} ${bname}←${sname} w:${ct.w} fee:${ct.fee}</div>`;
      });
    }
  }
  econ.innerHTML=econHtml;
  document.getElementById('rail').appendChild(econ);
}
// ---- tabs ----
function showTab(which){
  ['world','iso','saga'].forEach(function(t){
    document.getElementById('page'+t.charAt(0).toUpperCase()+t.slice(1)).classList.toggle('on',t===which);
    document.getElementById('tab'+t.charAt(0).toUpperCase()+t.slice(1)).classList.toggle('on',t===which);
  });
  isoActivate(which==='iso');   // spin the voxel view up only while it's on screen
}
// ---- the web-native tile map (SPEC_DASHBOARD) ----
// Sprite-source-agnostic: emoji today (CSP-safe, zero-asset, a wide contextual vocabulary); a CC0 pixel
// atlas can drop in later behind these same keys. Terrain ints match VoxelType; '' means paint the
// ground colour only (bare sand/air/stone read cleaner as flat fills than as glyphs).
const TERRAIN_FILL={0:null,1:'#c2b280',2:'#6b6d72',3:'#33424a',18:'#2f6fb3',7:'#8a7a4a'};
const TERRAIN_EMOJI={4:'🍞',5:'💀',6:'🧱',8:'🌱',9:'🌾',10:'🟧',11:'🟨',12:'🛞',13:'⚙️',
  14:'🪵',15:'🚧',16:'🕸️',17:'🏰',19:'🌿',20:'🫐',21:'🏚️'};
// CC0 Kenney atlas: VoxelType int -> [col,row] on the 57x31 sheet (16px tiles, 1px margin, stride 17).
// Loaded from /api/atlas.png (served from 'self'); until it loads (or if absent) the emoji/fill above stand in.
const ATLAS_TILE={1:[8,0],2:[7,0],4:[54,15],5:[49,9],6:[24,12],7:[6,0],8:[3,9],9:[3,6],
  10:[45,10],11:[42,11],12:[53,18],13:[49,16],14:[16,10],15:[13,12],16:[51,14],
  17:[20,12],18:[0,0],19:[22,9],20:[23,10],21:[53,12]};
// Per-cell VARIANTS for otherwise-flat ground: a big expanse of ONE tile reads as a grey slab (STONE's
// [7,0] is a near-featureless grey-blue). A type listed here picks one of a few DETAILED sibling stone
// tiles by a stable (x,y) hash, so the surface reads as varied rocky terrain instead of a flat colour.
const ATLAS_VARIANTS={2:[[7,0],[7,1],[6,3]]};   // STONE: grey-blue flat + pebbly sibling + lighter worn cobble
function tileHash(x,y){let h=((x*73856093)^(y*19349663))>>>0;h^=h>>>13;return (h>>>0);}
const ATLAS_T=16, ATLAS_S=17;
let atlas=new Image(), atlasReady=false;
atlas.onload=function(){atlasReady=true;drawGrid();
  if(typeof ISO!=='undefined'&&ISO.on){ISO.mats={};isoPoll();}};   // upgrade iso terrain to sliced tiles
atlas.onerror=function(){atlasReady=false;};
atlas.src='/api/atlas.png';
const UNIT_EMOJI={worker:'🐜',forager:'🐜',soldier:'⚔️',scout:'🔭',priest:'🕯️',queen:'👑'};
const BEAST_EMOJI={cricket:'🦗',ant:'🐜',fly:'🪰',small_spider:'🕷️',spider:'🕷️',scorpion:'🦂',
  snake:'🐍',hornets:'🐝',cat:'🐈',mouse:'🐁',rodent:'🐁',rabbit:'🐇',squirrel:'🐿️',guppy:'🐟'};
function entEmoji(key){
  if(key==='maw')return'👑';
  if(key&&key.indexOf('beast:')===0)return BEAST_EMOJI[key.slice(6)]||'•';
  return UNIT_EMOJI[key]||'🐜';
}
let grid=null;
function drawGrid(){
  const cv=document.getElementById('map'); if(!cv||!grid)return;
  const w=grid.w,h=grid.h,cell=grid.cell,owner=grid.owner,colors=grid.colors||{};
  const px=16, ph=16;                 // draw tiles 1:1 at native atlas size; CSS scales the canvas to fit
  cv.width=px*w; cv.height=ph*h;
  const ctx=cv.getContext('2d'); ctx.clearRect(0,0,cv.width,cv.height);
  ctx.imageSmoothingEnabled=false;   // crisp pixel-art tiles, no blur on upscale
  ctx.textAlign='center'; ctx.textBaseline='middle'; ctx.font=Math.floor(px*0.82)+'px serif';
  for(let x=0;x<w;x++)for(let y=0;y<h;y++){
    const t=cell[x*h+y];
    const a=atlasReady?ATLAS_TILE[t]:null;
    if(a){ctx.drawImage(atlas,a[0]*ATLAS_S,a[1]*ATLAS_S,ATLAS_T,ATLAS_T,x*px,y*ph,px,ph);}
    else{const fill=TERRAIN_FILL[t];
      if(fill!==undefined&&fill!==null){ctx.fillStyle=fill;ctx.fillRect(x*px,y*ph,px,ph);}
      const em=TERRAIN_EMOJI[t]; if(em){ctx.fillText(em,x*px+px/2,y*ph+ph/2);}}
    const o=owner[x*h+y];
    if(o>=0&&colors[o]){const c=colors[o];ctx.fillStyle='rgba('+c[0]+','+c[1]+','+c[2]+',0.32)';
      ctx.fillRect(x*px,y*ph,px,ph);}
  }
  (grid.ents||[]).forEach(function(e){
    ctx.fillText(entEmoji(e.key),e.x*px+px/2,e.y*ph+ph/2);
  });
  cv._px=px;
}
// ---- tool palette + click/drag placement ----
// The full droppable-item palette (SPEC_DASHBOARD: "items that can be dropped should be
// available on every map page, not on a separate keeper's page"). Click a tool, then click a
// cell -- on BOTH the 2D Terrarium map (buildPalette/placeAt) and the Isometric view
// (buildIsoTools/isoPick's drop branch), which share this exact same list.
const TOOLS=[
  {id:'food',label:'🍞 Feed',url:'/api/keeper/food'},
  {id:'seed',label:'🌱 Seeds',url:'/api/keeper/seed'},
  {id:'rain',label:'🌧️ Rain',url:'/api/keeper/water',body:{big:false}},
  {id:'crickets',label:'🦗 Crickets',url:'/api/keeper/release',body:{species:'cricket'}},
  {id:'ants',label:'🐜 Ants',url:'/api/keeper/release',body:{species:'ant'}},
  {id:'small_spider',label:'🕷️ Small Spider',url:'/api/keeper/release',body:{species:'small_spider'}},
  {id:'fly',label:'🪰 Flies',url:'/api/keeper/release',body:{species:'fly'}},
  {id:'squirrel',label:'🐿️ Squirrel',url:'/api/keeper/release',body:{species:'squirrel'}},
  {id:'rabbit',label:'🐇 Rabbit',url:'/api/keeper/release',body:{species:'rabbit'}},
  {id:'mouse',label:'🐁 Mouse',url:'/api/keeper/release',body:{species:'mouse'}},
  {id:'topple',label:'⛏️ Topple',url:'/api/keeper/topple',danger:true},
  {id:'gift_abacus',label:'🧮 Abacus',url:'/api/keeper/gift?kind=abacus',variant:'gold'},
  {id:'gift_watch',label:'⌚ Watch',url:'/api/keeper/gift?kind=watch',variant:'gold'},
  {id:'gift_calculator',label:'🔢 Calculator',url:'/api/keeper/gift?kind=calculator',variant:'gold'},
  {id:'gift_pi',label:'🍇 Raspberry Pi',url:'/api/keeper/gift?kind=pi',variant:'gold'},
  {id:'mat_toothpick',label:'🦷 Toothpick',url:'/api/keeper/material',body:{kind:'toothpick'}},
  {id:'mat_string',label:'🧵 String',url:'/api/keeper/material',body:{kind:'string'}},
  {id:'mat_log',label:'🪵 Lincoln Log',url:'/api/keeper/material',body:{kind:'lincoln_log'}},
  {id:'mat_pipe',label:'🔧 Copper Pipe',url:'/api/keeper/material',body:{kind:'copper_pipe'}},
  {id:'mat_tacks',label:'📌 Tacks',url:'/api/keeper/material',body:{kind:'tacks'}},
  {id:'ignite',label:'🔥 Firecracker',url:'/api/keeper/ignite',danger:true,variant:'wrath'},
  {id:'deluge',label:'🌊 Deluge',url:'/api/keeper/water',body:{big:true},danger:true,variant:'wrath'},
  {id:'spider',label:'🕷️ Big Spider',url:'/api/keeper/release',body:{species:'spider'},danger:true,variant:'wrath'},
  {id:'scorpion',label:'🦂 Scorpion',url:'/api/keeper/release',body:{species:'scorpion'},danger:true,variant:'wrath'},
  {id:'snake',label:'🐍 Snake',url:'/api/keeper/release',body:{species:'snake'},danger:true,variant:'wrath'},
  {id:'hornets',label:'🐝 Hornets',url:'/api/keeper/release',body:{species:'hornets'},danger:true,variant:'wrath'},
  {id:'heat',label:'🥵 Heat',url:'/api/keeper/temp',body:{dir:'heat'},danger:true,variant:'wrath'},
  {id:'cold',label:'🥶 Cold',url:'/api/keeper/temp',body:{dir:'cold'},danger:true,variant:'wrath'},
  {id:'cat',label:'🐈 The Cat',url:'/api/keeper/cat',danger:true,variant:'wrath'},
];
let tool='food';
function buildPalette(){
  const p=document.getElementById('palette'); if(!p||p._built)return; p._built=true;
  TOOLS.forEach(function(t){
    const b=document.createElement('button');
    b.className='tool'+(t.danger?' danger':'')+(t.variant?' '+t.variant:'')+(t.id===tool?' on':'');
    b.textContent=t.label; b.dataset.id=t.id;
    b.onclick=function(){tool=t.id;
      p.querySelectorAll('.tool').forEach(function(x){x.classList.toggle('on',x.dataset.id===tool);});};
    p.appendChild(b);
  });
}
function cellFromEvent(ev){
  const cv=document.getElementById('map'); const r=cv.getBoundingClientRect();
  const px=cv._px||10; const scale=cv.width/r.width;
  const x=Math.floor((ev.clientX-r.left)*scale/px);
  const y=Math.floor((ev.clientY-r.top)*scale/px);
  return {x:x,y:y};
}
let painting=false, lastCell='', lastFire=0;
function placeAt(x,y){
  const t=TOOLS.find(function(z){return z.id===tool;}); if(!t)return;
  if(!grid||x<0||y<0||x>=grid.w||y>=grid.h)return;
  const body=Object.assign({x:x,y:y},t.body||{});
  post(t.url,body);
}
function bindCanvas(){
  const cv=document.getElementById('map'); if(!cv||cv._bound)return; cv._bound=true;
  cv.addEventListener('mousedown',function(ev){painting=true;const c=cellFromEvent(ev);
    lastCell=c.x+','+c.y;lastFire=Date.now();placeAt(c.x,c.y);});
  cv.addEventListener('mousemove',function(ev){if(!painting)return;
    const c=cellFromEvent(ev);const k=c.x+','+c.y;const now=Date.now();
    if(k!==lastCell&&now-lastFire>120){lastCell=k;lastFire=now;placeAt(c.x,c.y);}}); // throttled paint
  window.addEventListener('mouseup',function(){painting=false;});
}
let zCap=null;   // null = full surface; otherwise the peel depth
function bindDepth(){
  const s=document.getElementById('zslider');if(!s||s._bound)return;s._bound=true;
  s.addEventListener('input',function(){
    zCap=+s.value;const full=grid&&zCap>=grid.d-1;
    document.getElementById('zlabel').textContent=full?'surface':('z '+zCap+' (peeled)');
    if(full)zCap=null;pollGrid();
  });
}
async function pollGrid(){try{
  const u=(zCap!=null)?('/api/grid?zmax='+zCap):'/api/grid';
  const r=await fetch(u);
  if(r.ok){grid=await r.json();
    const s=document.getElementById('zslider');
    if(s&&+s.max===1&&grid.d){s.max=grid.d-1;s.value=grid.d-1;}   // size the slider once d is known
    drawGrid();}}catch(e){}}
async function poll(){try{const r=await fetch('/api/state');if(r.ok){state=await r.json();render();}}
  catch(e){}}

// ---- Isometric voxel view (SPEC_DASHBOARD DB11) ----
// Full 3D volume: solids translucent, life opaque, air clear — the z-levels the top-down map collapses.
function b64u8(s){const bin=atob(s);const a=new Uint8Array(bin.length);
  for(let i=0;i<bin.length;i++)a[i]=bin.charCodeAt(i);return a;}
// vivid, high-contrast per-player palette (clear who owns what — sim colours can be muddy/similar)
const PLAYER_COLORS=[[255,205,0],[0,214,255],[255,64,220],[124,252,64],[255,138,0],[255,60,60],[92,148,255],[236,236,236]];
function pcol(id){return id>=0?PLAYER_COLORS[id%PLAYER_COLORS.length]:[190,120,210];}
const ISO={on:false,init:false,timer:null,raf:0,scene:null,cam:null,ren:null,solids:null,ents:null,
  orbit:{th:Math.PI*0.25,ph:Math.PI*0.34,rad:90,tx:0,ty:6,tz:0,drag:false,pan:false,lx:0,ly:0}};
function isoInit(){
  if(ISO.init||!window.THREE)return;
  const cont=document.getElementById('isoContainer');
  const W=cont.clientWidth||900,H=cont.clientHeight||520;
  ISO.scene=new THREE.Scene();ISO.scene.background=new THREE.Color(0x0a0b0f);
  ISO.cam=new THREE.PerspectiveCamera(45,W/H,0.1,4000);
  ISO.ren=new THREE.WebGLRenderer({antialias:true});ISO.ren.setPixelRatio(devicePixelRatio);
  ISO.ren.setSize(W,H);cont.appendChild(ISO.ren.domElement);
  ISO.scene.add(new THREE.AmbientLight(0xffffff,0.72));
  const dl=new THREE.DirectionalLight(0xffffff,0.68);dl.position.set(0.5,1,0.35);ISO.scene.add(dl);
  // a soft sky gradient background + matching fog (Minecraft daylight, kept muted for the tank)
  const sky=document.createElement('canvas');sky.width=2;sky.height=256;
  const sctx=sky.getContext('2d'),sg=sctx.createLinearGradient(0,0,0,256);
  sg.addColorStop(0,'#20304f');sg.addColorStop(0.62,'#38506e');sg.addColorStop(1,'#61788f');
  sctx.fillStyle=sg;sctx.fillRect(0,0,2,256);
  ISO.scene.background=new THREE.CanvasTexture(sky);
  ISO.scene.fog=new THREE.Fog(0x44566f,70,300);
  ISO.tileOpacity=0.85;                                            // fallback opacity (palette / non-graded tiles)
  // Depth-graded opacity: the SURFACE (topmost voxel per column) is the strongest so looking straight down
  // reads as solid ground; deeper layers fade so tunnels/gaps in the surface still reveal the interior.
  ISO.surfOpacity=0.97; ISO.subOpacity=0.34;
  ISO.atlasTex=new THREE.TextureLoader().load('/api/atlas.png',function(){ // re-render once the CC0 sheet loads
    if(ISO.on){cancelAnimationFrame(ISO.raf);ISO.raf=requestAnimationFrame(isoLoop);}});
  ISO.atlasTex.magFilter=THREE.NearestFilter;ISO.atlasTex.minFilter=THREE.NearestFilter;
  ISO.mats={};ISO.geoms={};ISO.emo={};                             // plain-mat / per-tile-geometry / emoji caches
  const cv=ISO.ren.domElement,o=ISO.orbit;
  cv.addEventListener('dblclick',function(){o.th=Math.PI*0.25;o.ph=Math.PI*0.34;o._framed=false;});
  cv.addEventListener('mousedown',function(e){o.drag=true;o.pan=(e.button===2);o.lx=e.clientX;o.ly=e.clientY;
    o.dsx=e.clientX;o.dsy=e.clientY;});
  cv.addEventListener('contextmenu',function(e){e.preventDefault();});
  window.addEventListener('mouseup',function(e){
    if(o.drag&&ISO.tool&&ISO.tool!=='look'){
      const moved=Math.abs(e.clientX-o.dsx)+Math.abs(e.clientY-o.dsy);
      if(moved<5)isoPick(e);          // a click (not a drag) with a build tool -> break/place
    }
    o.drag=false;});
  window.addEventListener('mousemove',function(e){if(!o.drag)return;
    const dx=e.clientX-o.lx,dy=e.clientY-o.ly;o.lx=e.clientX;o.ly=e.clientY;
    if(o.pan){o.tx-=dx*0.04;o.ty+=dy*0.04;}
    else{o.th-=dx*0.006;o.ph=Math.max(0.05,Math.min(Math.PI*0.9,o.ph+dy*0.006));}});
  cv.addEventListener('wheel',function(e){e.preventDefault();
    o.rad=Math.max(8,Math.min(400,o.rad*(1+e.deltaY*0.001)));},{passive:false});
  ISO.init=true;
}
function isoCam(){const o=ISO.orbit;
  const x=o.tx+o.rad*Math.sin(o.ph)*Math.cos(o.th);
  const y=o.ty+o.rad*Math.cos(o.ph);
  const z=o.tz+o.rad*Math.sin(o.ph)*Math.sin(o.th);
  ISO.cam.position.set(x,y,z);ISO.cam.lookAt(o.tx,o.ty,o.tz);}
function isoLoop(){if(!ISO.on)return;isoCam();ISO.ren.render(ISO.scene,ISO.cam);
  ISO.raf=requestAnimationFrame(isoLoop);}
// DB16 Revision 6 (2026-07-26): a per-group single-layer depth-peel technique was attempted here
// (depth-only prepass to find the nearest surface per pixel per depth group, then a shade pass
// drawing only that surface) and REVERTED after Tier-2 GPU verification
// (tools/oit_check.html) caught it failing -- see SPEC_DASHBOARD DB16 Revision 7 for the full
// isolation-test log. Root cause: this vendored three.js r128 build does not respect `depthTest`
// for `transparent:true` materials across separate render() calls in the way the technique
// requires, confirmed via six independent isolation tests (opaque materials work correctly;
// transparent materials do not, regardless of depthWrite/side/sortObjects, or even forcing
// transparent:false + explicit blending). This is a genuine library-level finding, not a guess --
// exactly what the Tier-2 harness exists to catch before shipping. Standard alpha-over blending
// (Revision 5, isoBuildMesh below) remains the shipped behavior.
const _dummy3=window.THREE?new THREE.Object3D():null, _col3=window.THREE?new THREE.Color():null;
function isoGrow(mesh,cap,geom,mat){
  if(mesh&&mesh.userData.cap>=cap)return mesh;
  if(mesh){ISO.scene.remove(mesh);mesh.geometry.dispose();mesh.dispose&&mesh.dispose();}
  const m=new THREE.InstancedMesh(geom,mat,Math.ceil(cap*1.3)+512);
  m.userData.cap=Math.ceil(cap*1.3)+512;m.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
  ISO.scene.add(m);return m;
}
function isoTile(){
  // ONE shared up-facing unit plane; each voxel type gets its own tile texture (default UVs 0..1).
  if(ISO._tile)return ISO._tile;
  const g=new THREE.PlaneGeometry(1,1);g.rotateX(-Math.PI/2);ISO._tile=g;return g;
}
function isoTileMat(type, tile, opacity){
  // per voxel-type material whose texture is the tile SLICED out of the already-loaded 2D `atlas` image
  // (the exact reliable path the 2D map + emoji use — no TextureLoader/shared-UV timing bug). Falls back
  // to a flat palette colour (uncached) until the atlas image is ready, then upgrades.
  const op=(opacity!==undefined)?opacity:ISO.tileOpacity;
  const a=tile||ATLAS_TILE[type];                                 // explicit variant tile, else the type's base
  if(a&&typeof atlasReady!=='undefined'&&atlasReady){
    const key=type+':'+a[0]+','+a[1]+':'+op;                      // cache per (type,tile,opacity) so all coexist
    if(ISO.mats[key])return ISO.mats[key];
    const c=document.createElement('canvas');c.width=c.height=16;
    const x=c.getContext('2d');x.imageSmoothingEnabled=false;
    x.drawImage(atlas,a[0]*17,a[1]*17,16,16,0,0,16,16);            // cut this tile from the CC0 sheet
    const tex=new THREE.CanvasTexture(c);tex.magFilter=THREE.NearestFilter;tex.minFilter=THREE.NearestFilter;
    const m=new THREE.MeshBasicMaterial({map:tex,transparent:true,opacity:op,
      depthWrite:false,side:THREE.DoubleSide});
    ISO.mats[key]=m;return m;
  }
  const p=(ISO._pal&&ISO._pal[type])||[120,120,120];              // atlas not ready (or no tile): flat colour
  return new THREE.MeshBasicMaterial({color:new THREE.Color(p[0]/255,p[1]/255,p[2]/255),
    transparent:true,opacity:op,depthWrite:false,side:THREE.DoubleSide});
}
// ---- creatures as emoji sprites (the CC0 terrain pack has NO animals; emoji names them all) ----
const ENT_EMOJI={cat:'🐈',mouse:'🐁',rodent:'🐁',rabbit:'🐇',squirrel:'🐿️',cricket:'🦗',ant:'🐜',
  fly:'🪰',small_spider:'🕷️',spider:'🕷️',scorpion:'🦂',snake:'🐍',hornets:'🐝',guppy:'🐟',
  worker:'🐜',forager:'🐜',soldier:'⚔️',scout:'🔎',priest:'🕯️',queen:'👑'};
function entChar(key){
  if(key==='maw')return'👾';                          // the queen — something zerg-ish
  if(key&&key.indexOf('beast:')===0)return ENT_EMOJI[key.slice(6)]||'🐛';
  return ENT_EMOJI[key]||'🐜';                        // colony units are ant-like
}
function emojiTex(ch){
  if(ISO.emo[ch])return ISO.emo[ch];
  const c=document.createElement('canvas');c.width=c.height=64;
  const x=c.getContext('2d');x.font='50px serif';x.textAlign='center';x.textBaseline='middle';
  x.fillText(ch,32,36);
  const t=new THREE.CanvasTexture(c);t.magFilter=THREE.LinearFilter;ISO.emo[ch]=t;return t;
}
function isoLegend(D){
  const leg=document.getElementById('isoLegend');if(!leg)return;
  const ids=Object.keys(D.colors||{}).map(Number).sort(function(a,b){return a-b;});
  let html='<div style="font-weight:bold;margin-bottom:4px;color:var(--sand)">Houses</div>';
  ids.forEach(function(id){
    const c=pcol(id),sw='rgb('+c[0]+','+c[1]+','+c[2]+')';
    const co=(state&&state.colonies)?state.colonies.find(function(x){return x.id===id;}):null;
    const name=(co&&co.house)||('Colony '+id);
    html+='<div><span style="display:inline-block;width:11px;height:11px;background:'+sw+
      ';border-radius:2px;margin-right:7px;vertical-align:middle"></span>'+name+'</div>';
  });
  html+='<div style="margin-top:7px;border-top:1px solid var(--line);padding-top:5px;color:var(--dim)">'+
    '👾 maw · 🐜 unit (house-tinted)<br>🐈🦗🕷️🦂 wild beasts (natural)</div>';
  leg.innerHTML=html;
}
function isoBuild(D){
  if(!ISO.init)return;
  if(ISO.blueprintGroup){ISO.scene.remove(ISO.blueprintGroup);   // leaving DB16 mode -- clear its meshes
    ISO.blueprintGroup.children.forEach(function(m){m.geometry.dispose();m.material.dispose();});
    ISO.blueprintGroup=null;}
  const n=D.n,xs=b64u8(D.xs),ys=b64u8(D.ys),zs=b64u8(D.zs),t=b64u8(D.t),o=b64u8(D.o);
  const colcol=D.colors||{},cx=D.w/2,cy=D.h/2;
  ISO._meshCx=cx;ISO._meshCy=cy;ISO._lastD=D;   // cached for isoPick's drop-tool ground raycast
  ISO._pal=D.palette||{};
  // solids: one textured InstancedMesh per voxel type (CC0 sprite on the faces), owner-tinted, translucent
  if(ISO.solidGroup){ISO.scene.remove(ISO.solidGroup);
    ISO.solidGroup.children.forEach(function(c){if(c.dispose)c.dispose();});}
  ISO.solidGroup=new THREE.Group();ISO.scene.add(ISO.solidGroup);
  const geom=isoTile();
  const dum=_dummy3,col=_col3,buckets={};
  // topmost voxel z per column: that voxel is the SURFACE (opaque); everything below fades (see-through)
  const topz={};
  for(let i=0;i<n;i++){const ck=xs[i]*4096+ys[i];if(zs[i]>(topz[ck]===undefined?-1:topz[ck]))topz[ck]=zs[i];}
  // bucket by (type, per-cell variant, surface/sub): variants texture the expanse; surface tier stays opaque
  for(let i=0;i<n;i++){
    const ty=t[i],vs=ATLAS_VARIANTS[ty];
    const surf=(zs[i]===topz[xs[i]*4096+ys[i]]);
    let key=ty,tile=null;
    if(vs){const vi=tileHash(xs[i],ys[i])%vs.length;tile=vs[vi];key=ty+'#'+vi;}   // stable per-cell pick
    key+=surf?'|s':'|d';
    (buckets[key]||(buckets[key]={ty:ty,tile:tile,surf:surf,ids:[]})).ids.push(i);
  }
  for(const key in buckets){
    const bk=buckets[key],idx=bk.ids;
    const mesh=new THREE.InstancedMesh(geom,isoTileMat(bk.ty,bk.tile,bk.surf?ISO.surfOpacity:ISO.subOpacity),idx.length);
    const vmap=new Array(idx.length);
    for(let k=0;k<idx.length;k++){const i=idx[k];
      dum.position.set(xs[i]-cx+0.5,zs[i]+0.5,ys[i]-cy+0.5);dum.updateMatrix();mesh.setMatrixAt(k,dum.matrix);
      vmap[k]=[xs[i],ys[i],zs[i]];                     // instanceId -> world voxel (for break/place picking)
      // very light owner tint so the tile image stays true (sand looks like sand)
      const ow=o[i];let r=1,g=1,b=1;
      if(ow!==255){const c=pcol(ow);r=0.85+0.15*c[0]/255;g=0.85+0.15*c[1]/255;b=0.85+0.15*c[2]/255;}
      col.setRGB(r,g,b);mesh.setColorAt(k,col);
    }
    mesh.userData.vox=vmap;
    mesh.instanceMatrix.needsUpdate=true;if(mesh.instanceColor)mesh.instanceColor.needsUpdate=true;
    ISO.solidGroup.add(mesh);
  }
  isoBuildEntities(D);
}
// Layer 2 (entities: units/objects/plants/beasts/maw) -- SHARED between isoBuild (DB13/DB14/DB15)
// and isoBuildMesh (DB16 Blueprint/Cutaway): always opaque, always camera-facing, regardless of
// which solid/opening render mode is active underneath.
function isoBuildEntities(D){
  const cx=D.w/2,cy=D.h/2;
  // creatures: emoji SPRITES that always face the camera — a cat looks like a cat, an ant like an ant,
  // the maw a zerg-ish 👾. Owned life gets a light house tint; wild beasts keep their natural emoji colour.
  const E=D.ents||[];
  if(ISO.entGroup){ISO.scene.remove(ISO.entGroup);
    ISO.entGroup.children.forEach(function(s){if(s.material)s.material.dispose();});}
  ISO.entGroup=new THREE.Group();ISO.scene.add(ISO.entGroup);
  E.forEach(function(e){
    const big=(e.key==='maw'),wild=(e.key&&e.key.indexOf('beast:')===0);
    const mat=new THREE.SpriteMaterial({map:emojiTex(entChar(e.key)),transparent:true,depthTest:false});
    if(!wild&&e.owner>=0){const c=pcol(e.owner);
      mat.color.setRGB(0.75+0.25*c[0]/255,0.75+0.25*c[1]/255,0.75+0.25*c[2]/255);}
    const s=new THREE.Sprite(mat);
    s.position.set(e.x-cx+0.5,e.z+(big?1.9:1.0),e.y-cy+0.5);
    s.scale.set(big?3.4:1.9,big?3.4:1.9,1);s.renderOrder=20;
    ISO.entGroup.add(s);
  });
  isoLegend(D);
  if(!ISO.orbit._framed){ISO.orbit.rad=Math.max(D.w,D.h)*1.15;ISO.orbit.ty=D.d*0.35;ISO.orbit._framed=true;}
}
// ---- DB16: Blueprint/Cutaway mode -- greedy-meshed quads, rendered as BOUNDARY LINES only ----
// (Revision 3: no fill polygon -- see isoBuildMesh's docstring comment below for why.)
const ISO_OPENING_COLOR=[0.55,0.42,0.30];   // warm "lantern-lit chamber floor" tone, independent of type palette
function isoQuadCorners(q){
  // Returns 4 corner [x,y,z] scene positions (matches isoBuild's world->scene convention:
  // sceneX=worldX-cx, sceneY=worldZ (height), sceneZ=worldY-cy) for one merged quad.
  const cx=ISO._meshCx,cy=ISO._meshCy;
  const u0=q.u0,v0=q.v0,u1=q.u0+q.uw,v1=q.v0+q.vh,c=q.coord;
  if(q.axis==='z'){          // horizontal plane: u=x, v=y, fixed height=coord
    return [[u0-cx,c,v0-cy],[u1-cx,c,v0-cy],[u1-cx,c,v1-cy],[u0-cx,c,v1-cy]];
  }
  if(q.axis==='x'){          // vertical plane facing +/-x: u=y, v=z, fixed x=coord-cx
    return [[c-cx,v0,u0-cy],[c-cx,v0,u1-cy],[c-cx,v1,u1-cy],[c-cx,v1,u0-cy]];
  }
  // axis==='y': vertical plane facing +/-y: u=x, v=z, fixed y=coord-cy
  return [[u0-cx,v0,c-cy],[u1-cx,v0,c-cy],[u1-cx,v1,c-cy],[u0-cx,v1,c-cy]];
}
// Revision 3 (removed fill entirely -- WRONG, corrected by Revision 4 below; kept for history):
// "remember populous? ... think like water. water you can literally see through. imagine water
// doesn't get darker as you look through it." Misread as "draw no fill, lines only."
//
// Revision 4 (2026-07-25, user verbatim, correcting Revision 3): "you didn't fill in the shaded
// transparency layers (for land and water) ... I gave you a water analogy that you can see the
// COLOR of the water, I expect the same for land, it just has a transparency alpha that is
// consistent throughout wherever that continuous space draws through." Attempted fix: CustomBlending
// + MaxEquation, reasoning that max(alpha,alpha)=alpha regardless of stack depth. THIS WAS WRONG AND
// REVERTED (see Revision 5) -- against an opaque sky background, per-channel color max converges to
// whichever operand has the higher raw channel value, which in practice reads as the material's own
// UN-attenuated color with no visible blending at all: the screenshot showed fully OPAQUE sand, worse
// than before, not the intended translucency. Untested GPU blend-mode trivia shipped without a way to
// visually verify it -- a real mistake, not a defensible tradeoff.
//
// Revision 5 (2026-07-25): reverted to STANDARD alpha-over blending (three.js default), the only
// technique here that is unambiguously, verifiably correct without live rendering. Boundary lines
// stay. Honest limitation, stated plainly: standard blending DOES compound somewhat when many
// translucent surfaces of a view ray stack (that's the nature of "over" compositing, not a bug) --
// true depth-independent translucency (order-independent transparency) is a materially larger,
// separate rendering technique (multi-pass peeling or a weighted-blended OIT accumulation buffer),
// not a one-line blend-mode fix. Flagged for the user to evaluate against this real (not broken)
// baseline before investing in that bigger lift.
function isoBuildMesh(D){
  if(!ISO.init)return;
  ISO._meshCx=D.w/2;ISO._meshCy=D.h/2;
  ISO._pal=D.palette||{};
  if(ISO.blueprintGroup){ISO.scene.remove(ISO.blueprintGroup);
    ISO.blueprintGroup.children.forEach(function(m){m.geometry.dispose();m.material.dispose();});}
  ISO.blueprintGroup=new THREE.Group();ISO.scene.add(ISO.blueprintGroup);
  if(ISO.solidGroup){ISO.scene.remove(ISO.solidGroup);ISO.solidGroup=null;}   // DB13/15 per-voxel group, unused here
  const byLayer={ground_solid:[],above_ground:[],opening:[]};
  (D.quads||[]).forEach(function(q){(byLayer[q.layer]||byLayer.ground_solid).push(q);});
  const edgeMode=ISO.edgeMode||'full';
  // Silhouette/coarse modes need edge-sharing counted across the WHOLE mesh (all layers), not
  // per-layer -- an above_ground cap and the ground_solid wall beneath it share a real edge too.
  const edgeKey=function(a,c2){
    const r=function(v){return Math.round(v*64);};   // quantize to cancel float jitter, not geometry
    const p1=[r(a[0]),r(a[1]),r(a[2])],p2=[r(c2[0]),r(c2[1]),r(c2[2])];
    return (p1<p2?p1.concat(p2):p2.concat(p1)).join(',');
  };
  let edgeCount=null,edgeTypes=null;
  if(edgeMode!=='full'){
    edgeCount={};edgeTypes={};
    const waterTy=String(D.water_ty);
    (D.quads||[]).forEach(function(q){
      const corners=isoQuadCorners(q);
      // Phase, not material: aether (air, no quad at all) / earth (any solid, regardless of which
      // material -- sand next to stone is still one "earth" mass) / water. Only a phase CHANGE is
      // a boundary worth a line; two different solids touching are not.
      const phase=(String(q.ty)===waterTy)?'water':'earth';
      for(let k=0;k<4;k++){
        const key=edgeKey(corners[k],corners[(k+1)%4]);
        edgeCount[key]=(edgeCount[key]||0)+1;
        (edgeTypes[key]||(edgeTypes[key]=new Set())).add(phase);
      }
    });
  }
  for(const layer in byLayer){
    const qs=byLayer[layer];if(!qs.length)continue;
    const positions=[],colors=[],lineVerts=[],lineColors=[];
    const fillAlpha=(layer==='opening')?0.55:0.4;   // ONE constant alpha for this whole layer, any depth
    qs.forEach(function(q){
      const corners=isoQuadCorners(q);
      // Fill and line both take the MATERIAL's own color (water's is blue, stone's is grey, sand's
      // is tan, ...) -- no face-orientation shading, no per-layer flat tint: the color IS the material.
      const p=(layer==='opening')?ISO_OPENING_COLOR.map(function(v){return v*255;})
                                  :((ISO._pal&&ISO._pal[String(q.ty)])||[120,120,120]);
      const r=p[0]/255,g=p[1]/255,b=p[2]/255;
      [0,1,2,0,2,3].forEach(function(ci){
        const c=corners[ci];positions.push(c[0],c[1],c[2]);colors.push(r,g,b);
      });
      if(edgeMode==='none'){
        // No boundary lines at all -- the translucent fill IS the shape. Open air draws no quad
        // (nothing there to fill), so absence of color already reads as open space; a solid mass
        // reads as its own silhouette through stacked alpha. Cheapest possible mode: skip the
        // whole edge-corner loop, lineVerts/lineColors stay empty for this layer.
        return;
      }
      for(let k=0;k<4;k++){
        const a=corners[k],c2=corners[(k+1)%4];
        if(edgeMode==='phase'){
          // Draw only phase boundaries -- aether/earth/water -- not material boundaries. This
          // edge borders void (count===1: aether on the other side, always a real line) or two
          // DIFFERENT phases meet here (types.size>1: earth against water). A same-phase seam
          // (two different solids touching, or a same-phase single-voxel stair step) shares this
          // edge between two quads of the identical phase -- count>1 AND types.size===1 -- and is
          // skipped: color may still shift block-by-block inside one earth mass, but no line.
          const key=edgeKey(a,c2);
          if(edgeCount[key]>1 && edgeTypes[key].size===1) continue;
        } else if(edgeMode!=='full'){
          if(edgeCount[edgeKey(a,c2)]>1) continue;
          // 'coarse' goes one step further than 'silhouette': on live terrain, height varies by a
          // single voxel almost every column, so nearly every step edge is UNIQUE (nothing to
          // dedupe against) and silhouette alone barely thins the staircase. 'coarse' drops any
          // edge shorter than 3.5 world units outright -- eats fine single-step relief in exchange
          // for a genuinely calmer outline; 'silhouette' is the fidelity-preserving option instead.
          if(edgeMode==='coarse'){
            const dx=a[0]-c2[0],dy=a[1]-c2[1],dz=a[2]-c2[2];
            if(Math.sqrt(dx*dx+dy*dy+dz*dz)<3.5) continue;
          }
        }
        lineVerts.push(a[0],a[1],a[2],c2[0],c2[1],c2[2]);
        lineColors.push(r,g,b,r,g,b);
      }
    });
    const geo=new THREE.BufferGeometry();
    geo.setAttribute('position',new THREE.Float32BufferAttribute(positions,3));
    geo.setAttribute('color',new THREE.Float32BufferAttribute(colors,3));
    // Standard alpha-over blending (three.js default) -- verifiably correct without live rendering,
    // unlike the reverted MaxEquation attempt. depthWrite:false so every layer along the ray still
    // shows through (the x-ray requirement); DoubleSide so a quad reads the same from either side.
    const mat=new THREE.MeshBasicMaterial({vertexColors:true,side:THREE.DoubleSide,
      transparent:true,opacity:fillAlpha,depthWrite:false});
    ISO.blueprintGroup.add(new THREE.Mesh(geo,mat));
    const lineGeo=new THREE.BufferGeometry();
    lineGeo.setAttribute('position',new THREE.Float32BufferAttribute(lineVerts,3));
    lineGeo.setAttribute('color',new THREE.Float32BufferAttribute(lineColors,3));
    const lineMat=new THREE.LineBasicMaterial({vertexColors:true,transparent:true,
      opacity:(layer==='opening')?1.0:0.85,depthWrite:false});
    ISO.blueprintGroup.add(new THREE.LineSegments(lineGeo,lineMat));
  }
  if(!ISO.orbit._framed){ISO.orbit.rad=Math.max(D.w,D.h)*1.15;ISO.orbit.ty=D.d*0.35;ISO.orbit._framed=true;}
}
async function isoPoll(){try{
  const p=[];if(ISO.izCap!=null)p.push('zmax='+ISO.izCap);
  if(ISO.blueprint){                          // DB16: greedy-meshed 4-layer Cutaway mode
    const u='/api/voxel_mesh?'+p.join('&');
    const r=await fetch(u);if(r.ok){const D=await r.json();
      const s=document.getElementById('izslider');
      if(s&&+s.max===1&&D.d){s.max=D.d-1;s.value=D.d-1;}
      isoBuildMesh(D);
      // entities still come from /api/voxels (D.ents) -- fetch once alongside for the sprite layer
      const er=await fetch('/api/voxels?'+p.concat(['surface=1']).join('&'));
      if(er.ok){const ED=await er.json();isoBuildEntities(ED);}
    }
    return;
  }
  if(ISO.surface)p.push('surface=1');else p.push('volume=1');   // default: every solid layer (see-through stack)
  const u='/api/voxels?'+p.join('&');
  const r=await fetch(u);if(r.ok){const D=await r.json();
    const s=document.getElementById('izslider');
    if(s&&+s.max===1&&D.d){s.max=D.d-1;s.value=D.d-1;}
    isoBuild(D);}}catch(e){}}
// ---- 3D break/place picking (the Minecraft loop) ----
function isoPick(e){
  if(!window.THREE)return;
  const cv=ISO.ren.domElement,rect=cv.getBoundingClientRect();
  const m=new THREE.Vector2(((e.clientX-rect.left)/rect.width)*2-1,-((e.clientY-rect.top)/rect.height)*2+1);
  const rc=new THREE.Raycaster();rc.setFromCamera(m,ISO.cam);
  if(ISO.tool==='drop'&&ISO.dropItem){
    // Drop tools only need the WORLD (x,y) under the cursor -- raycast against whichever ground
    // group is currently visible (DB15's per-voxel solidGroup, or DB16's Cutaway blueprintGroup)
    // and read the hit point directly; no per-instance vox metadata required (unlike break/place).
    const ground=ISO.blueprintGroup||ISO.solidGroup;if(!ground)return;
    const hits=rc.intersectObjects(ground.children,false);
    if(!hits.length)return;
    const p=hits[0].point,cx=ISO._meshCx!=null?ISO._meshCx:(ISO._lastD?ISO._lastD.w/2:0),
          cy=ISO._meshCy!=null?ISO._meshCy:(ISO._lastD?ISO._lastD.h/2:0);
    const x=Math.round(p.x+cx-0.5),y=Math.round(p.z+cy-0.5);
    const t=ISO.dropItem,body=Object.assign({x:x,y:y},t.body||{});
    post(t.url,body).then(isoPoll);
    return;
  }
  if(!ISO.solidGroup)return;
  const hits=rc.intersectObjects(ISO.solidGroup.children,false);
  if(!hits.length)return;
  const h=hits[0],v=h.object.userData.vox&&h.object.userData.vox[h.instanceId];
  if(!v)return;
  if(ISO.tool==='break'){post('/api/keeper/break',{x:v[0],y:v[1],z:v[2]}).then(isoPoll);}
  else if(ISO.tool==='place'){
    const nr=h.face.normal;                       // box axes align with world (instances are pure translation)
    // scene axes -> voxel axes: sceneX=x, sceneY=z(up), sceneZ=y
    const tx=v[0]+Math.round(nr.x),ty=v[1]+Math.round(nr.z),tz=v[2]+Math.round(nr.y);
    post('/api/keeper/place',{x:tx,y:ty,z:tz,kind:ISO.block}).then(isoPoll);
  }
}
const ISO_TOOLS=[
  {id:'look',label:'👁 Look'},
  {id:'break',label:'⛏️ Break',danger:true},
  {id:'place',block:'sand',label:'⬜ Sand'},
  {id:'place',block:'stone',label:'⬛ Stone'},
  {id:'place',block:'wall',label:'🧱 Wall'},
  {id:'place',block:'water',label:'💧 Water'},
];
function buildIsoTools(){
  const p=document.getElementById('isoTools');if(!p||p._built)return;p._built=true;
  ISO.tool='look';ISO.block='sand';
  ISO_TOOLS.forEach(function(t){
    const b=document.createElement('button');b.className='tool'+(t.danger?' danger':'')+(t.id==='look'?' on':'');
    b.textContent=t.label;b.dataset.key=t.id+(t.block||'');
    b.onclick=function(){ISO.tool=t.id;if(t.block)ISO.block=t.block;ISO.dropItem=null;
      p.querySelectorAll('.tool').forEach(function(x){x.classList.toggle('on',x.dataset.key===b.dataset.key);});};
    p.appendChild(b);
  });
  // The SAME droppable-item palette as the 2D map -- click a tool, then click a spot in the
  // 3D view (isoPick's drop branch raycasts the ground to find x,y under the cursor).
  TOOLS.forEach(function(t){
    const b=document.createElement('button');
    b.className='tool'+(t.danger?' danger':'')+(t.variant?' '+t.variant:'');
    b.textContent=t.label;b.dataset.key='drop:'+t.id;
    b.onclick=function(){ISO.tool='drop';ISO.dropItem=t;
      p.querySelectorAll('.tool').forEach(function(x){x.classList.toggle('on',x.dataset.key===b.dataset.key);});};
    p.appendChild(b);
  });
  const fb=document.createElement('button');fb.className='tool';fb.id='isoSurfBtn';fb.textContent='🗺 Surface only';
  fb.onclick=isoToggleSurface;p.appendChild(fb);
  ISO.blueprint=true;                  // Cutaway is the DEFAULT iso view now, not an opt-in toggle
  const bb=document.createElement('button');bb.className='tool on';bb.id='isoBlueprintBtn';
  bb.textContent='💠 X-ray view';bb.onclick=isoToggleBlueprint;p.appendChild(bb);
  ISO.edgeMode='none';                  // user-confirmed: fill alone reads shape unambiguously, see isoBuildMesh's EDGE_MODES
  const eb=document.createElement('button');eb.className='tool on';eb.id='isoEdgeBtn';
  eb.textContent='▦ edges: none';eb.onclick=isoCycleEdgeMode;p.appendChild(eb);
}
function isoToggleSurface(){
  // Surface only = just the top tile per column; default = every layer (see through the stack)
  ISO.surface=!ISO.surface;
  document.getElementById('isoSurfBtn').textContent=ISO.surface?'🧊 All layers':'🗺 Surface only';
  isoPoll();
}
const ISO_EDGE_MODES=['full','silhouette','coarse','phase','none'];
function isoCycleEdgeMode(){
  // Five candidate boundary-line strategies, cycled live so they can be A/B'd without a reload:
  // 'full' = every quad draws all 4 edges (the original, dense-looking baseline).
  // 'silhouette' = an edge is drawn only if it is NOT shared with another quad at the identical
  //   3D position -- shared edges are interior seams between two merged faces and cancel out,
  //   leaving only true boundary/void edges. On real terrain, most single-voxel stair steps are
  //   still unique edges (nothing to cancel against), so this barely thins dense terracing.
  // 'coarse' = silhouette edges, plus drop any edge shorter than 3.5 world units outright. Also
  //   barely helps on real terrain: the dense look comes from many genuinely LONG contour lines
  //   (one per terrace level), not short stair-step fragments, so length filtering has little to cut.
  // 'phase' = trace phase boundaries, not material boundaries: aether (open air, never drawn --
  //   there's no quad there to begin with), earth (any solid, whatever it's made of) and water.
  //   Draw an edge only where phase actually changes -- earth/aether, water/aether, earth/water --
  //   never between two different solids or two water cells. One contiguous earth mass can shift
  //   color block-by-block (sand next to stone next to dirt) with zero interior lines.
  // 'none' = no lines at all. The stacked translucent fills alone define every shape: open air is
  //   simply the absence of a quad, so it already reads as empty space with zero drawing cost.
  const i=ISO_EDGE_MODES.indexOf(ISO.edgeMode);
  ISO.edgeMode=ISO_EDGE_MODES[(i+1)%ISO_EDGE_MODES.length];
  document.getElementById('isoEdgeBtn').textContent='▦ edges: '+ISO.edgeMode;
  isoPoll();
}
function isoToggleBlueprint(){
  // DB16: greedy-meshed, flat-shaded, 4-layer Cutaway mode -- a new toggle, additive alongside
  // the existing DB13/DB14/DB15 translucent x-ray view (not a replacement).
  ISO.blueprint=!ISO.blueprint;
  document.getElementById('isoBlueprintBtn').classList.toggle('on',ISO.blueprint);
  document.getElementById('isoBlueprintBtn').textContent=ISO.blueprint?'💠 X-ray view':'⛏️ Cutaway';
  isoPoll();
}
function bindIsoDepth(){
  const s=document.getElementById('izslider');if(!s||s._bound)return;s._bound=true;
  s.addEventListener('input',function(){const full=(+s.value>=+s.max);ISO.izCap=full?null:+s.value;
    document.getElementById('izlabel').textContent=full?'full':('z '+s.value+' (peeled)');isoPoll();});
}
function isoResize(){if(!ISO.init)return;const cont=document.getElementById('isoContainer');
  const W=cont.clientWidth||900,H=cont.clientHeight||520;
  ISO.cam.aspect=W/H;ISO.cam.updateProjectionMatrix();ISO.ren.setSize(W,H);}
window.addEventListener('resize',isoResize);
function isoActivate(on){
  ISO.on=on;
  if(on){
    if(!window.THREE){document.getElementById('isoHud').textContent='3D engine failed to load';return;}
    if(!ISO.init){isoInit();isoResize();buildIsoTools();bindIsoDepth();}
    isoPoll(); if(!ISO.timer)ISO.timer=setInterval(isoPoll,1200);
    cancelAnimationFrame(ISO.raf);ISO.raf=requestAnimationFrame(isoLoop);
  }else{
    if(ISO.timer){clearInterval(ISO.timer);ISO.timer=null;}
    cancelAnimationFrame(ISO.raf);
  }
}

buildPalette(); bindCanvas(); bindDepth();
setInterval(poll,500);
setInterval(pollGrid,500);
poll(); pollGrid();
</script></body></html>"""


def main():
    parser = argparse.ArgumentParser(description="The Keeper's Console")
    parser.add_argument("--persist", type=str, default="terrarium.db",
                        help="terrarium sqlite checkpoint (default: resume "
                             "terrarium.db, autosave to it)")
    parser.add_argument("--fresh", action="store_true",
                        help="ignore saved state and start new")
    parser.add_argument("--sps", type=float, default=6.0)
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--host", type=str, default="127.0.0.1",
                        help="bind address. Default 127.0.0.1 (localhost "
                             "only). Inside the isolated container, console "
                             "mode passes 0.0.0.0 so the host's published "
                             "loopback port can reach it - safe because the "
                             "port is published ONLY to the host's 127.0.0.1.")
    parser.add_argument("--width", type=int, default=80)
    parser.add_argument("--height", type=int, default=40)
    parser.add_argument("--depth", type=int, default=20)
    parser.add_argument("--colonies", type=int, default=4)
    parser.add_argument("--canon", action="store_true",
                        help="seat the novella's four houses (CH1)")
    parser.add_argument("--no-dynamic", action="store_true",
                        help="disable dynamic population + succession (baseline: ON)")
    parser.add_argument("--no-neural", action="store_true",
                        help="disable neural hive minds (baseline: ON with PyTorch)")
    parser.add_argument("--max-cores", type=int, default=2,
                        help="cap the process to N CPU cores so the console does not hog the box "
                             "(default 2; 0 = no cap). Pins CPU affinity + torch threads.")
    args = parser.parse_args()

    # Bound the CPU footprint FIRST — torch/BLAS thread pools otherwise grab every core.
    from cpu_cap import cap_cpu
    cap_cpu(args.max_cores)

    import sandkings as _sk                       # water engineering is baseline — non-optional
    _sk.HYDRO_SOURCES_ENABLED = True
    print("[keeper] HYDRO - the oasis springs; water engineering is live")

    sim = None
    if args.persist and not args.fresh:
        sim = load_checkpoint(args.persist)  # None if missing/incompatible
        if sim is not None:
            print(f"[keeper] resumed {args.persist} at step {sim.step_count}")
    if sim is None:
        sim = SandKingsSimulation(width=args.width, height=args.height,
                                  depth=args.depth, num_colonies=args.colonies,
                                  canon=args.canon,
                                  dynamic_population=not getattr(args, 'no_dynamic', False))
        # --fresh: stamp the new world as the newest checkpoint NOW so it supersedes the
        # stale terrarium even before the first autosave (load reads the newest row).
        if args.fresh and args.persist:
            from sandkings import save_checkpoint
            save_checkpoint(sim, args.persist)
            print(f"[keeper] fresh terrarium persisted to {args.persist} - prior save superseded")
    # Neural hive minds are baseline (on unless --no-neural). Seed brains for fresh
    # + resumed-without-brains colonies so the hive thinks and concept probes learn.
    import sandkings as _sk
    if getattr(args, 'no_neural', False):
        for colony in sim.colonies:
            colony.genome.use_neural = False
    elif _sk.NEURAL_AVAILABLE:
        from neural_hive import HiveMindBrain, SoldierLayer
        from sandkings import UnitType
        for colony in sim.colonies:
            colony.genome.use_neural = True
            if colony.genome.brain is None:
                colony.genome.brain = HiveMindBrain()
            for unit in colony.units:
                if (unit.unit_type == UnitType.SOLDIER
                        and getattr(unit, 'brain_layer', None) is None):
                    unit.brain_layer = SoldierLayer(); unit.brain_layer.steps_alive = 0
        print("[keeper] NEURAL hive minds active - the hive thinks; probes learn")

    # Autosave to terrarium.db whether fresh or resumed — --fresh overwrites it (skips the
    # LOAD above), so the fresh game becomes what a later plain resume picks up.
    runner = TerrariumRunner(sim, sps=args.sps, save_path=args.persist)

    # DB12: the live LLM saga now starts inside create_app() itself (so `sandkings.py --live --web` gets
    # it too, not just this standalone entrypoint) — see create_app()'s own DB12 comment.
    app = create_app(runner)
    runner.start()
    import uvicorn
    print(f"[keeper] console live on {args.host}:{args.port}")
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
