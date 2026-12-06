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
        "woodcutting",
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
TACTICAL_VERBS: Tuple[str, ...] = (
    "STEP",
    "WORK",
    "FORAGE",
    "BUILD",
    "STRIKE",
    "CHARGE",
    "BRACE",
    "AID_SUBDUE",
)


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

    def get_weights(self) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        """Return copies of weights for cross-generation GA heritability."""
        return self.w1.copy(), self.b1.copy(), self.w2.copy(), self.b2.copy()

    def set_weights(self, weights: Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]) -> None:
        """Load weights (shape-checked) from GA prior."""
        w1, b1, w2, b2 = weights
        if w1.shape == self.w1.shape and w2.shape == self.w2.shape:
            self.w1 = w1.astype(np.float32, copy=True)
            self.b1 = b1.astype(np.float32, copy=True)
            self.w2 = w2.astype(np.float32, copy=True)
            self.b2 = b2.astype(np.float32, copy=True)

    @classmethod
    def mutate_from_parents(
        cls,
        p1: "SpawnSubnetwork",
        p2: Optional["SpawnSubnetwork"] = None,
        rng: Optional[np.random.Generator] = None,
        rate: float = 0.08,
    ) -> "SpawnSubnetwork":
        """Cross-generation GA inheritance + Gaussian mutation of Spawn priors."""
        child = cls(seed=17, hidden_dim=p1.b1.shape[0], lr=p1.lr)
        g = rng if rng is not None else np.random.default_rng(17)
        w1, b1, w2, b2 = p1.get_weights()
        if p2 is not None and p2.w1.shape == w1.shape:
            pw1, pb1, pw2, pb2 = p2.get_weights()
            alpha = 0.5
            w1 = alpha * w1 + (1.0 - alpha) * pw1
            b1 = alpha * b1 + (1.0 - alpha) * pb1
            w2 = alpha * w2 + (1.0 - alpha) * pw2
            b2 = alpha * b2 + (1.0 - alpha) * pb2
        w1 = np.clip(w1 + g.normal(0.0, rate, size=w1.shape), -2.5, 2.5)
        w2 = np.clip(w2 + g.normal(0.0, rate, size=w2.shape), -2.5, 2.5)
        child.set_weights((w1, b1, w2, b2))
        return child


def legal_action_mask(
    is_worker: bool = True,
    has_enemy_in_reach: bool = False,
    has_downed_adj: bool = False,
    has_work_adj: bool = False,
    can_charge: bool = False,
) -> np.ndarray:
    """Hard affordance mask over TACTICAL_VERBS (guarantee, not hint)."""
    mask = np.zeros(len(TACTICAL_VERBS), dtype=bool)
    mask[0] = True                  # STEP always legal
    mask[1] = is_worker and has_work_adj
    mask[2] = is_worker             # FORAGE
    mask[3] = is_worker             # BUILD
    mask[4] = has_enemy_in_reach    # STRIKE
    mask[5] = has_enemy_in_reach and can_charge
    mask[6] = True                  # BRACE
    mask[7] = has_downed_adj        # AID_SUBDUE
    return mask


def select_masked_action(
    out: np.ndarray,
    mask: np.ndarray,
    dz_hint: int = 0,
) -> Tuple[Tuple[int, int, int], str]:
    """Map network output + hard mask to (dx, dy, dz) step and legal verb."""
    dx = 1 if out[0] > 0.25 else (-1 if out[0] < -0.25 else 0)
    dy = 1 if out[1] > 0.25 else (-1 if out[1] < -0.25 else 0)
    dz = max(-1, min(1, int(dz_hint)))
    scores = np.array([
        float(abs(out[0]) + abs(out[1])) * 0.5,  # STEP
        float(out[2]) + 0.3,                     # WORK
        float(out[4]),                           # FORAGE
        float(out[3]),                           # BUILD
        float(out[5]) + 0.4,                     # STRIKE
        float(out[5]) + 0.5,                     # CHARGE
        -float(out[5]) * 0.3,                    # BRACE
        0.65,                                    # AID_SUBDUE
    ], dtype=np.float32)
    masked_scores = np.where(mask, scores, -1e9)
    best_idx = int(np.argmax(masked_scores))
    return (dx, dy, dz), TACTICAL_VERBS[best_idx]
