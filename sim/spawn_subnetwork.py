"""Pheromone-coupled smaller-scale Spawn sub-networks ("noodley appendages").

Spec: docs/specs/SPEC_MAW_BRAINS_DF.md (T2 / T5).
"""

from dataclasses import dataclass, field
from typing import Optional, Sequence, Tuple

import numpy as np

try:
    from unit_facets import LABOR_ROLES, UnitFacets
except ImportError:
    LABOR_ROLES = (
        "mining",
        "masonry",
        "operate_pump",
        "haul_water",
        "farming",
        "foraging",
        "combat",
        "crafting",
    )
    UnitFacets = object  # type: ignore

_LABOR_INDEX = {name: i for i, name in enumerate(LABOR_ROLES)}
_PHEROMONE_FEAT_DIM = 15  # 5 channels (4 PheromoneLayer + 1 work_beacon) * 3 (here, best_dx, best_dy)
_TERRAIN_FEAT_DIM = 5     # air, solid, water_depth, food_near, danger_near
_FACET_SUMMARY_DIM = 4    # skill_for_labor, item_bonus, stress, bravery
SPAWN_INPUT_DIM = _PHEROMONE_FEAT_DIM + _TERRAIN_FEAT_DIM + len(LABOR_ROLES) + _FACET_SUMMARY_DIM
SPAWN_OUTPUT_DIM = 6      # [move_dx, move_dy, work_urge, build_urge, forage_urge, combat_urge]


@dataclass
class AppendageState:
    """Lightweight per-unit runtime state for Spawn sub-network."""

    last_input: Optional[np.ndarray] = None
    last_hidden: Optional[np.ndarray] = None
    last_output: np.ndarray = field(default_factory=lambda: np.zeros(SPAWN_OUTPUT_DIM, dtype=np.float32))
    eligibility: float = 0.0


def sense_local_pheromones(
    trails: Optional[np.ndarray],
    work_plane: Optional[np.ndarray],
    pos: Tuple[int, int, int],
    colony_id: int,
) -> np.ndarray:
    """Sense local strength + (dx, dy) gradient across 4 PheromoneLayer channels + work_plane."""
    feat = np.zeros(_PHEROMONE_FEAT_DIM, dtype=np.float32)
    if trails is None:
        return feat
    gx, gy, gz = trails.shape[:3]
    x, y, z = int(pos[0]), int(pos[1]), int(pos[2])
    if not (0 <= x < gx and 0 <= y < gy and 0 <= z < gz):
        return feat

    n_channels = min(4, trails.shape[4])
    for ch in range(n_channels):
        here = float(trails[x, y, z, colony_id, ch])
        best_val = here
        bdx, bdy = 0.0, 0.0
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                nx, ny = x + dx, y + dy
                if 0 <= nx < gx and 0 <= ny < gy:
                    val = float(trails[nx, ny, z, colony_id, ch])
                    if val > best_val:
                        best_val = val
                        bdx, bdy = float(dx), float(dy)
        base = ch * 3
        feat[base] = min(5.0, here)
        feat[base + 1] = bdx
        feat[base + 2] = bdy

    if work_plane is not None and 0 <= colony_id < work_plane.shape[3]:
        here = float(work_plane[x, y, z, colony_id])
        best_val = here
        bdx, bdy = 0.0, 0.0
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                nx, ny = x + dx, y + dy
                if 0 <= nx < gx and 0 <= ny < gy:
                    val = float(work_plane[nx, ny, z, colony_id])
                    if val > best_val:
                        best_val = val
                        bdx, bdy = float(dx), float(dy)
        feat[12] = min(5.0, here)
        feat[13] = bdx
        feat[14] = bdy

    return np.nan_to_num(feat, nan=0.0, posinf=5.0, neginf=-5.0)


def emit_task_pheromone(
    trails: Optional[np.ndarray],
    work_plane: Optional[np.ndarray],
    pos: Tuple[int, int, int],
    colony_id: int,
    labor_role: str,
    strength: float = 0.35,
) -> None:
    """Deposit local stigmergy into PheromoneLayer or work_plane based on active labor."""
    if trails is None:
        return
    gx, gy, gz = trails.shape[:3]
    x, y, z = int(pos[0]), int(pos[1]), int(pos[2])
    if not (0 <= x < gx and 0 <= y < gy and 0 <= z < gz):
        return

    s = max(0.0, min(2.0, float(strength)))
    if labor_role in ("foraging", "farming"):
        trails[x, y, z, colony_id, 0] += s  # FOOD_TRAIL
    elif labor_role == "combat":
        trails[x, y, z, colony_id, 3] += s  # RALLY
    else:
        if work_plane is not None and 0 <= colony_id < work_plane.shape[3]:
            work_plane[x, y, z, colony_id] += s
        else:
            trails[x, y, z, colony_id, 2] += s  # TERRITORY


class SpawnSubnetwork:
    """Interconnected lightweight micro-network for individual Spawn units."""

    def __init__(self, seed: int = 17, hidden_dim: int = 16, lr: float = 0.02):
        rng = np.random.default_rng(seed)
        self.w1 = rng.normal(0.0, 0.25, size=(SPAWN_INPUT_DIM, hidden_dim)).astype(np.float32)
        self.b1 = np.zeros(hidden_dim, dtype=np.float32)
        self.w2 = rng.normal(0.0, 0.25, size=(hidden_dim, SPAWN_OUTPUT_DIM)).astype(np.float32)
        self.b2 = np.zeros(SPAWN_OUTPUT_DIM, dtype=np.float32)
        self.lr = float(lr)

    def encode_input(
        self,
        pheromone_feat: np.ndarray,
        terrain_summary: Sequence[float],
        labor_role: str,
        facets: Optional[UnitFacets] = None,
    ) -> np.ndarray:
        x = np.zeros(SPAWN_INPUT_DIM, dtype=np.float32)
        x[:_PHEROMONE_FEAT_DIM] = np.nan_to_num(pheromone_feat[:_PHEROMONE_FEAT_DIM], nan=0.0)
        t_off = _PHEROMONE_FEAT_DIM
        t_arr = np.asarray(terrain_summary[:_TERRAIN_FEAT_DIM], dtype=np.float32)
        x[t_off : t_off + len(t_arr)] = np.nan_to_num(t_arr, nan=0.0)
        l_off = t_off + _TERRAIN_FEAT_DIM
        l_idx = _LABOR_INDEX.get(labor_role, _LABOR_INDEX["foraging"])
        x[l_off + l_idx] = 1.0
        f_off = l_off + len(LABOR_ROLES)
        if facets is not None:
            x[f_off] = float(facets.skills.get(labor_role))
            x[f_off + 1] = float(facets.items.bonus_for(labor_role))
            x[f_off + 2] = float(facets.disposition.stress)
            x[f_off + 3] = float(facets.disposition.traits.get("bravery", 0.5))
        return np.clip(np.nan_to_num(x, nan=0.0, posinf=5.0, neginf=-5.0), -5.0, 5.0)

    def forward(self, x: np.ndarray, state: Optional[AppendageState] = None) -> np.ndarray:
        x_clean = np.clip(np.nan_to_num(x, nan=0.0, posinf=5.0, neginf=-5.0), -5.0, 5.0)
        h = np.tanh(x_clean @ self.w1 + self.b1)
        out = np.tanh(h @ self.w2 + self.b2)
        if state is not None:
            state.last_input = x_clean
            state.last_hidden = h
            state.last_output = out
            state.eligibility = min(1.0, state.eligibility * 0.9 + 0.25)
        return out

    def update_local(self, state: AppendageState, reward: float) -> None:
        """Fast local eligibility/Hebbian-like weight nudge (zero autograd overhead)."""
        if state.last_hidden is None or abs(reward) < 1e-6:
            return
        r = max(-1.0, min(1.0, float(reward)))
        scale = self.lr * r * max(0.1, state.eligibility)
        delta_w2 = np.outer(state.last_hidden, state.last_output) * scale
        self.w2 = np.clip(self.w2 + delta_w2, -2.5, 2.5)
        state.eligibility *= 0.5
