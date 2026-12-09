"""Minimal Conway/StarCraft RPG Voxel-Physics Substrate (T18).

Spec: docs/specs/SPEC_SKIRMISH_TACTICS.md
Pure deterministic physics laws (zero heuristic board-score tables):
1. Stamina ledger (`stamina`, `max_stamina`)
2. Real 3D Cover & Elevation + Reach
3. 4-State Status Lifecycle (`READY -> WOUNDED -> SHAKEN -> DOWNED -> CORPSE`)
4. Unified Check (`resolve_dc_check`) & Engagement / Parting Strikes
5. Composable Feats (`PHALANX`, `CHARGE`, `REACH`, `AID_SALVAGE`, `CLIMB`)
"""

from typing import Sequence, Tuple

STAMINA_MAX = 10.0
_COVER_VOXEL_NAMES = frozenset({"STONE", "CASTLE", "WOOD_WALL", "TUNNEL_WALL"})


def ensure_tactical_fields(unit) -> None:
    """Lazily attach minimal tactical fields to a SandKing (v2.16 checkpoint safe)."""
    if not hasattr(unit, "stamina"):
        unit.stamina = STAMINA_MAX
    if not hasattr(unit, "max_stamina"):
        unit.max_stamina = STAMINA_MAX
    if not hasattr(unit, "tactical_state"):
        unit.tactical_state = "READY"
    if not hasattr(unit, "braced"):
        unit.braced = False


def spend_stamina(unit, cost: float) -> bool:
    """Spend stamina if available; return True on success."""
    ensure_tactical_fields(unit)
    if unit.stamina < cost:
        return False
    unit.stamina = max(0.0, float(unit.stamina) - float(cost))
    return True


def regen_stamina(unit, amount: float = 1.5) -> float:
    """Regenerate stamina up to max_stamina."""
    ensure_tactical_fields(unit)
    unit.stamina = min(float(unit.max_stamina), float(unit.stamina) + float(amount))
    return unit.stamina


def in_reach(
    atk_pos: Tuple[int, int, int],
    def_pos: Tuple[int, int, int],
    atk_feats: Sequence[str] = (),
    has_spear: bool = False,
) -> bool:
    """Check 3D Chebyshev horizontal & vertical reach."""
    dx = abs(atk_pos[0] - def_pos[0])
    dy = abs(atk_pos[1] - def_pos[1])
    dz = abs(atk_pos[2] - def_pos[2])
    extended = ("REACH" in atk_feats) or ("RANGED_SPIT" in atk_feats) or bool(has_spear)
    max_xy = 2 if extended else 1
    max_z = 2 if extended else 1
    return max(dx, dy) <= max_xy and dz <= max_z


def cover_and_elevation_mods(
    world,
    atk_pos: Tuple[int, int, int],
    def_pos: Tuple[int, int, int],
) -> Tuple[int, int]:
    """Return (elevation_hit_mod, defender_cover_mitigation) from real 3D voxels."""
    elev_mod = max(-1, min(2, int(atk_pos[2]) - int(def_pos[2])))
    cover = 0
    if world is not None:
        dx, dy, dz = def_pos
        for ox, oy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx, ny = dx + ox, dy + oy
            if world.in_bounds(nx, ny, dz):
                vox = world.get_voxel(nx, ny, dz)
                if getattr(vox, "name", "") in _COVER_VOXEL_NAMES:
                    cover += 1
                    if cover >= 2:
                        break
    return elev_mod, cover


def update_tactical_state(unit) -> str:
    """Update unit.tactical_state from HP; preserves SHAKEN if still > 0 HP."""
    ensure_tactical_fields(unit)
    hp = getattr(unit, "health", 10)
    mhp = max(1, getattr(unit, "max_health", 10))
    if hp <= 0:
        unit.tactical_state = "DOWNED"
    elif hp <= mhp * 0.5:
        if unit.tactical_state != "SHAKEN":
            unit.tactical_state = "WOUNDED"
    elif unit.tactical_state != "SHAKEN":
        unit.tactical_state = "READY"
    return unit.tactical_state


def wounded_penalty(unit) -> int:
    """-1 check penalty when WOUNDED or SHAKEN."""
    st = getattr(unit, "tactical_state", "READY")
    return -1 if st in ("WOUNDED", "SHAKEN") else 0


def resolve_dc_check(rng, modifier: int, dc: int) -> Tuple[bool, int]:
    """Unified d20 check: natural 1 fails, natural 20 succeeds."""
    roll = rng.randint(1, 20)
    if roll == 1:
        return False, roll + modifier
    if roll == 20:
        return True, roll + modifier
    total = roll + int(modifier)
    return total >= int(dc), total


def apply_feat_combat_mods(
    atk_feats: Sequence[str],
    def_feats: Sequence[str],
    moved_steps: int = 0,
    allied_adj: bool = False,
) -> Tuple[int, int, int]:
    """Return (hit_mod, dmg_mod, def_mod) from up to 2 composable feats."""
    hit_mod = 0
    dmg_mod = 0
    def_mod = 0
    if "CHARGE" in atk_feats and moved_steps >= 2:
        hit_mod += 1
        dmg_mod += 1
    if "SHARP_CLAWS" in atk_feats:
        dmg_mod += 1
    if "PHALANX" in def_feats and allied_adj:
        def_mod += 1
    if "CHITIN_CARAPACE" in def_feats:
        def_mod += 1
    return hit_mod, dmg_mod, def_mod


def aid_downed(rng, healer, target, healer_feats: Sequence[str] = ()) -> bool:
    """Attempt to stabilize a DOWNED ally (DC 10, DC 8 with AID_SALVAGE)."""
    ensure_tactical_fields(target)
    if getattr(target, "tactical_state", "READY") != "DOWNED":
        return False
    dc = 8 if "AID_SALVAGE" in healer_feats else 10
    mod = wounded_penalty(healer)
    ok, _ = resolve_dc_check(rng, mod, dc)
    if ok:
        target.health = 1
        target.tactical_state = "WOUNDED"
    return ok


def check_parting_strike(
    rng,
    mover,
    old_pos: Tuple[int, int, int],
    new_pos: Tuple[int, int, int],
    enemies: Sequence,
    mover_feats: Sequence[str] = (),
    allied_adj: bool = False,
) -> int:
    """Trigger 1 free +2 parting strike when leaving adjacent awake melee enemy."""
    ensure_tactical_fields(mover)
    if getattr(mover, "braced", False) or ("PHALANX" in mover_feats and allied_adj):
        return 0
    for enemy in enemies:
        if getattr(enemy, "health", 0) <= 0:
            continue
        if getattr(enemy, "tactical_state", "READY") in ("SHAKEN", "DOWNED"):
            continue
        epos = enemy.position
        was_adj = max(abs(old_pos[0] - epos[0]), abs(old_pos[1] - epos[1])) <= 1 and abs(old_pos[2] - epos[2]) <= 1
        now_adj = max(abs(new_pos[0] - epos[0]), abs(new_pos[1] - epos[1])) <= 1 and abs(new_pos[2] - epos[2]) <= 1
        if was_adj and not now_adj:
            ok, _ = resolve_dc_check(rng, 2 + wounded_penalty(enemy), 11)
            if ok:
                dmg = max(1, int(getattr(enemy, "attack", 2)))
                mover.health = max(0, mover.health - dmg)
                update_tactical_state(mover)
                return dmg
            return 0
    return 0
