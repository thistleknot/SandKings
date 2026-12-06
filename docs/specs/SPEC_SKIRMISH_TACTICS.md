# SPEC: Minimal RPG Voxel-Physics Substrate (`SKIRMISH_TACTICS_ENABLED`)

Status: SPEC (Layer 9 / T18). Basis: `..\dungeon\src\dungeon_gm.py` (action masking), `..\skirmish-rpg\rules.md`, `sim/1pageskirmish.py`, and `..\persona` (`persona_llm.py`, `persona_v6.py`).

## 1. Feature Gate & Invariants
- `SKIRMISH_TACTICS_ENABLED = False` (module default OFF in `sim/sandkings.py`, registered in `run_tests.py._GATE_NAMES`).
- When `False`, combat, movement, and RNG draws are byte-identical to baseline.
- Zero chess-style heuristic board-score tables: all tactical emergence arises from 5 pure world laws in `sim/tactical_substrate.py`.

## 2. Five Pure Physics Laws
1. **Stamina (`stamina`, `max_stamina = 10.0`):** single exertion ledger for `CHARGE`, `dz=+1` climbs, `WATER` wading, and `BRACE`.
2. **Real 3D Cover & Elevation:** `dz = clamp(z_atk - z_def, -1, 2)` hit modifier; `REACH` / `spear` extends range to Chebyshev `2` & `dz <= 2`; adjacent `STONE`/`CASTLE`/`WOOD_WALL`/`TUNNEL_WALL` provides up to `+2` cover mitigation.
3. **4-State Lifecycle (`READY -> WOUNDED -> SHAKEN -> DOWNED -> CORPSE`):** `<= 50%` HP is `WOUNDED` (`-1` check mod); `<= 0` HP is `DOWNED` (stabilized by `AID` DC 10 or finished/subjugated).
4. **Unified Check & Parting Strikes:** `resolve_dc_check(rng, mod, dc)` (`d20 + mod >= dc`, nat `1` fails / nat `20` succeeds); leaving melee adjacency without `BRACE` or `PHALANX` provokes 1 free `+2` parting strike.
5. **Max-2 Composable Feats:** `PHALANX`, `CHARGE`, `REACH`, `AID_SALVAGE`, `CLIMB`.
