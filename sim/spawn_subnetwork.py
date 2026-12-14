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
CASTE_PARAM_BINS = {
    "copper": (64, 160),
    "silver": (128, 192),
    "manager": (256, 512),
    "gold": (256, 768),
    "nous": (3072, 4096),
}


def align_to_32(val: float, lo: int, hi: int) -> int:
    """Round Gaussian-evolved parameter count to nearest 32 within [lo, hi] for CUDA stacking."""
    rounded = int(round(float(val) / 32.0) * 32)
    return max(int(lo), min(int(hi), rounded))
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
    lora_a: Optional[np.ndarray] = None
    lora_b: Optional[np.ndarray] = None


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
    """Interconnected lightweight micro-network for individual Spawn units (+ optional LoRA)."""

    def __init__(
        self,
        seed: int = 17,
        hidden_dim: int = 16,
        lr: float = 0.02,
        caste: Optional[str] = None,
        param_budget: Optional[int] = None,
        lora_rank: int = 0,
    ):
        rng = np.random.default_rng(seed)
        in_dim = SPAWN_INPUT_DIM
        if caste in CASTE_PARAM_BINS:
            lo, hi = CASTE_PARAM_BINS[caste]
            target = align_to_32(param_budget if param_budget is not None else (lo + hi) * 0.5, lo, hi)
            # Compress input projection if needed so (in_dim * h + h + h * out + out) fits [lo, hi] & %32==0
            in_dim = 10 if caste == "copper" else (16 if caste == "silver" else SPAWN_INPUT_DIM)
            # Solve h so total params (base + LoRA) stays within [lo, hi]
            denom = in_dim + SPAWN_OUTPUT_DIM + 1 + max(0, int(lora_rank))
            num = target - SPAWN_OUTPUT_DIM - max(0, int(lora_rank)) * SPAWN_OUTPUT_DIM
            hidden_dim = max(4, num // denom)
        self.in_dim = int(in_dim)
        self.hidden_dim = int(hidden_dim)
        self.caste = caste or "default"
        self.lora_rank = int(max(0, lora_rank))
        self.w1 = rng.normal(0.0, 0.25, size=(self.in_dim, self.hidden_dim)).astype(np.float32)
        self.b1 = np.zeros(self.hidden_dim, dtype=np.float32)
        self.w2 = rng.normal(0.0, 0.25, size=(self.hidden_dim, SPAWN_OUTPUT_DIM)).astype(np.float32)
        self.b2 = np.zeros(SPAWN_OUTPUT_DIM, dtype=np.float32)
        self.prior_w2 = self.w2.copy()
        self.lr = float(lr)

    def param_count(self) -> int:
        """Total trainable parameters (aligned to caste budget)."""
        base = self.w1.size + self.b1.size + self.w2.size + self.b2.size
        lora = self.lora_rank * (self.hidden_dim + SPAWN_OUTPUT_DIM) if self.lora_rank > 0 else 0
        return int(base + lora)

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
        raw = np.nan_to_num(np.asarray(x, dtype=np.float32), nan=0.0, posinf=5.0, neginf=-5.0)
        if raw.shape[0] > self.in_dim:
            x_proj = raw[: self.in_dim].copy()
            for idx in range(self.in_dim, raw.shape[0]):
                x_proj[idx % self.in_dim] += raw[idx]
        else:
            x_proj = raw[: self.in_dim]
        x_clean = np.clip(x_proj, -5.0, 5.0)
        h = np.tanh(x_clean @ self.w1 + self.b1)
        logits = h @ self.w2 + self.b2
        if state is not None and self.lora_rank > 0:
            if state.lora_a is None or state.lora_a.shape != (self.hidden_dim, self.lora_rank):
                state.lora_a = np.zeros((self.hidden_dim, self.lora_rank), dtype=np.float32)
                state.lora_b = np.ones((self.lora_rank, SPAWN_OUTPUT_DIM), dtype=np.float32) * 0.05
            logits = logits + (h @ state.lora_a) @ state.lora_b
        out = np.tanh(logits)
        if state is not None:
            state.last_input = x_clean
            state.last_hidden = h
            state.last_output = out
            state.eligibility = min(1.0, state.eligibility * 0.9 + 0.25)
        return out

    def update_local(self, state: AppendageState, reward: float) -> None:
        """Fast local eligibility/Hebbian-like weight nudge (+ per-unit LoRA accommodation)."""
        if state.last_hidden is None or abs(reward) < 1e-6:
            return
        r = max(-1.0, min(1.0, float(reward)))
        scale = self.lr * r * max(0.1, state.eligibility)
        if self.lora_rank > 0 and state.lora_a is not None and state.lora_b is not None:
            grad_b = np.outer(state.last_hidden @ state.lora_a, state.last_output) * scale
            grad_a = np.outer(state.last_hidden, state.last_output @ state.lora_b.T) * scale
            state.lora_b = np.clip(state.lora_b + grad_b, -1.5, 1.5)
            state.lora_a = np.clip(state.lora_a + grad_a, -1.5, 1.5)
        delta_w2 = np.outer(state.last_hidden, state.last_output) * scale
        self.w2 = np.clip(self.w2 + delta_w2, -2.5, 2.5)
        state.eligibility *= 0.5

    def get_weights(self) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        """Return copies of weights for cross-generation GA heritability."""
        return self.w1.copy(), self.b1.copy(), self.w2.copy(), self.b2.copy()

    def set_weights(self, weights: Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]) -> None:
        """Load weights (shape-checked) from GA prior; raises ValueError on shape mismatch."""
        w1, b1, w2, b2 = weights
        if (
            w1.shape != self.w1.shape
            or b1.shape != self.b1.shape
            or w2.shape != self.w2.shape
            or b2.shape != self.b2.shape
        ):
            raise ValueError(
                f"weight shape mismatch: got {(w1.shape, b1.shape, w2.shape, b2.shape)}, "
                f"expected {(self.w1.shape, self.b1.shape, self.w2.shape, self.b2.shape)}"
            )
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
        inheritance_fraction: float = 1.0,
    ) -> "SpawnSubnetwork":
        """Cross-generation GA inheritance + controlled cultural/Lamarckian delta + mutation."""
        caste_arg = p1.caste if p1.caste in CASTE_PARAM_BINS else None
        child = cls(
            seed=17,
            hidden_dim=p1.b1.shape[0],
            lr=p1.lr,
            caste=caste_arg,
            param_budget=p1.param_count() if caste_arg is not None else None,
            lora_rank=p1.lora_rank,
        )
        g = rng if rng is not None else np.random.default_rng(17)
        w1, b1, w2, b2 = p1.get_weights()
        frac = max(0.0, min(1.0, float(inheritance_fraction)))
        prior_w2 = getattr(p1, "prior_w2", w2)
        w2 = prior_w2 + frac * (w2 - prior_w2)
        if p2 is not None and p2.w1.shape == w1.shape and p2.w2.shape == w2.shape:
            pw1, pb1, pw2, pb2 = p2.get_weights()
            p2_prior = getattr(p2, "prior_w2", pw2)
            pw2 = p2_prior + frac * (pw2 - p2_prior)
            alpha = 0.5
            w1 = alpha * w1 + (1.0 - alpha) * pw1
            b1 = alpha * b1 + (1.0 - alpha) * pb1
            w2 = alpha * w2 + (1.0 - alpha) * pw2
            b2 = alpha * b2 + (1.0 - alpha) * pb2
        if rate > 0.0:
            w1 = np.clip(w1 + g.normal(0.0, rate, size=w1.shape), -2.5, 2.5)
            w2 = np.clip(w2 + g.normal(0.0, rate, size=w2.shape), -2.5, 2.5)
        child.set_weights((w1, b1, w2, b2))
        child.prior_w2 = child.w2.copy()
        return child


def trivium_target(
    td_return: float,
    local_val: float,
    outcome: float,
    triv: Tuple[float, float, float] = (0.34, 0.33, 0.33),
) -> float:
    """Compound Trivium RL target: a*lambda_return + b*local_val + c*outcome (chess-deep-q)."""
    a, b, c = triv
    return float(a * float(td_return) + b * float(local_val) + c * float(outcome))


class MawNoosphereNet:
    """Nous/Noosphere macro net (3,072-4,096 params, 32-aligned for CUDA stacking)."""

    def __init__(self, obs_dim: int = 39, param_budget: int = 3584, out_dim: int = 16, seed: int = 7):
        lo, hi = CASTE_PARAM_BINS["nous"]
        target = align_to_32(param_budget, lo, hi)
        denom = obs_dim + out_dim + 1
        h = max(32, align_to_32((target - out_dim) / denom, 32, 96))
        rng = np.random.default_rng(seed)
        self.obs_dim = obs_dim
        self.hidden_dim = h
        self.out_dim = out_dim
        self.w1 = rng.normal(0.0, 0.2, size=(obs_dim, h)).astype(np.float32)
        self.b1 = np.zeros(h, dtype=np.float32)
        self.w2 = rng.normal(0.0, 0.2, size=(h, out_dim)).astype(np.float32)
        self.b2 = np.zeros(out_dim, dtype=np.float32)

    def param_count(self) -> int:
        return int(self.w1.size + self.b1.size + self.w2.size + self.b2.size)

    def forward(self, obs: np.ndarray) -> np.ndarray:
        x = np.clip(np.nan_to_num(obs[: self.obs_dim], nan=0.0, posinf=5.0, neginf=-5.0), -5.0, 5.0)
        return np.tanh(np.tanh(x @ self.w1 + self.b1) @ self.w2 + self.b2)


def batch_forward_caste(
    x_batch: np.ndarray,
    w1: np.ndarray,
    b1: np.ndarray,
    w2: np.ndarray,
    b2: np.ndarray,
) -> np.ndarray:
    """Batched forward pass over stacked 32-aligned caste tensors (NumPy BLAS)."""
    xb = np.asarray(x_batch, dtype=np.float32)
    return np.tanh(np.tanh(xb @ w1 + b1) @ w2 + b2)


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
