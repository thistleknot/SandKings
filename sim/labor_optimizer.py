"""Pure-NumPy Box-Cox & normal-distribution Dwarf-Therapist labor optimizer.

Spec: docs/specs/SPEC_MAW_BRAINS_DF.md (T2 / T4).
"""

import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

from unit_facets import DISPOSITION_KEYS, LABOR_ROLES, PREFERENCE_KEYS, UnitFacets

FACET_DIM = len(LABOR_ROLES) * 2 + len(PREFERENCE_KEYS) + len(DISPOSITION_KEYS) + 2
PHI = (1.0 + math.sqrt(5.0)) / 2.0
_LOG_PHI = math.log(PHI)


def phi_log_utility(amount: float, scale: float = 30.0) -> float:
    """Inverse log_phi utility: each +1 equal-utility tier costs phi x more."""
    if amount <= 0.0 or scale <= 0.0:
        return 0.0
    return math.log1p(amount / scale) / _LOG_PHI


def box_cox_transform(
    x: np.ndarray,
    lam: Optional[float] = None,
    eps: float = 1e-6,
) -> Tuple[np.ndarray, float]:
    """Pure-NumPy Box-Cox power transform with MLE lambda selection.

    Shifts inputs to strictly positive values (x - min(x) + eps), then finds
    lambda in [-2.0, 2.0] maximizing the Gaussian profile log-likelihood.
    Constant or degenerate arrays return zeros with lam=1.0 (zero NaN/Inf).
    """
    arr = np.asarray(x, dtype=np.float64).ravel()
    n = arr.size
    if n == 0:
        return arr.copy(), 1.0
    arr = np.nan_to_num(arr, nan=0.0, posinf=0.0, neginf=0.0)
    x_pos = arr - float(np.min(arr)) + float(eps)
    if float(np.ptp(x_pos)) < 1e-9 or n < 2:
        return np.zeros(n, dtype=np.float64), 1.0

    def _transform(v: np.ndarray, lmb: float) -> np.ndarray:
        if abs(lmb) < 1e-7:
            return np.log(v)
        return (np.power(v, lmb) - 1.0) / lmb

    if lam is not None:
        return _transform(x_pos, float(lam)), float(lam)

    sum_log_x = float(np.sum(np.log(x_pos)))
    grid = np.linspace(-2.0, 2.0, 41)
    best_lam = 1.0
    best_ll = -np.inf
    for cand in grid:
        y = _transform(x_pos, float(cand))
        var = float(np.var(y))
        if var <= 1e-18 or not np.isfinite(var):
            continue
        ll = -0.5 * n * np.log(var) + (float(cand) - 1.0) * sum_log_x
        if np.isfinite(ll) and ll > best_ll:
            best_ll = ll
            best_lam = float(cand)

    return _transform(x_pos, best_lam), best_lam


def normal_standardize(y: np.ndarray) -> np.ndarray:
    """Zero-mean, unit-variance standardization with degenerate-column guard."""
    arr = np.asarray(y, dtype=np.float64)
    if arr.size <= 1:
        return np.zeros_like(arr, dtype=np.float64)
    arr = np.nan_to_num(arr, nan=0.0, posinf=0.0, neginf=0.0)
    std = float(np.std(arr))
    if std < 1e-9 or not np.isfinite(std):
        return np.zeros_like(arr, dtype=np.float64)
    mean = float(np.mean(arr))
    return (arr - mean) / std


def _default_facet_labor_matrix() -> np.ndarray:
    """Build baseline (FACET_DIM, K_labors) weight matrix mapping facets -> labors."""
    k = len(LABOR_ROLES)
    w = np.zeros((FACET_DIM, k), dtype=np.float64)
    # 1. Skill XP alignment
    for idx in range(k):
        w[idx, idx] = 1.4
    # 2. Item bonus alignment
    for idx in range(k):
        w[k + idx, idx] = 0.9
    # 3. Preference alignment
    pref_base = 2 * k
    pref_idx = {name: pref_base + i for i, name in enumerate(PREFERENCE_KEYS)}
    w[pref_idx["mining"], LABOR_ROLES.index("mining")] = 0.6
    w[pref_idx["mining"], LABOR_ROLES.index("masonry")] = 0.4
    w[pref_idx["waterworks"], LABOR_ROLES.index("operate_pump")] = 0.7
    w[pref_idx["waterworks"], LABOR_ROLES.index("haul_water")] = 0.6
    w[pref_idx["outdoors"], LABOR_ROLES.index("farming")] = 0.5
    w[pref_idx["outdoors"], LABOR_ROLES.index("foraging")] = 0.5
    w[pref_idx["outdoors"], LABOR_ROLES.index("woodcutting")] = 0.5
    w[pref_idx["combat"], LABOR_ROLES.index("combat")] = 0.8
    w[pref_idx["solitary"], LABOR_ROLES.index("crafting")] = 0.5
    # 4. Disposition alignment
    disp_base = pref_base + len(PREFERENCE_KEYS)
    disp_idx = {name: disp_base + i for i, name in enumerate(DISPOSITION_KEYS)}
    for j in range(k):
        w[disp_idx["hard_work"], j] = 0.35
    w[disp_idx["bravery"], LABOR_ROLES.index("combat")] = 0.75
    w[disp_idx["orderliness"], LABOR_ROLES.index("masonry")] = 0.4
    w[disp_idx["orderliness"], LABOR_ROLES.index("crafting")] = 0.4
    w[disp_idx["stress_vulnerability"], LABOR_ROLES.index("combat")] = -0.45
    # 5. Stress & thought valence
    stress_col = disp_base + len(DISPOSITION_KEYS)
    valence_col = stress_col + 1
    w[stress_col, LABOR_ROLES.index("combat")] = -0.5
    w[stress_col, LABOR_ROLES.index("operate_pump")] = -0.25
    for j in range(k):
        w[valence_col, j] = 0.2
    return w


@dataclass
class MawDesires:
    """Per-MAW interpretation of the labor optimizer grid (weights, goals, quotas)."""

    colony_id: int = 0
    goal_tag: str = "balanced"
    labor_bias: np.ndarray = field(default_factory=lambda: np.ones(len(LABOR_ROLES), dtype=np.float64))
    facet_weights: np.ndarray = field(default_factory=_default_facet_labor_matrix)
    quotas: Dict[str, int] = field(default_factory=dict)
    resource_utility: Tuple[float, float, float] = (0.0, 0.0, 0.0)
    realized_productivity: Dict[str, float] = field(default_factory=dict)

    def record_realized_delivery(self, role: str, delivered_value: float, steps_elapsed: int = 1) -> None:
        """Feed realized value/(travel+work time) back into labor_bias (Codex #4E)."""
        if role not in LABOR_ROLES or delivered_value <= 0:
            return
        rate = float(delivered_value) / max(1, int(steps_elapsed))
        prev = float(self.realized_productivity.get(role, rate))
        ema = 0.8 * prev + 0.2 * rate
        self.realized_productivity[role] = ema
        idx = LABOR_ROLES.index(role)
        self.labor_bias[idx] += min(0.8, 0.05 * ema)

    def update_resource_desires(self, food: float, wood: float, ore_total: float) -> None:
        """Apply log_phi diminishing returns to colony stockpiles and bias labor."""
        food_u = phi_log_utility(food, scale=30.0)
        wood_u = phi_log_utility(wood, scale=10.0)
        ore_u = phi_log_utility(ore_total, scale=10.0)
        self.resource_utility = (food_u, wood_u, ore_u)
        if food_u < 2.0:
            boost = (2.0 - food_u) * 0.4
            self.labor_bias[LABOR_ROLES.index("foraging")] += boost
            self.labor_bias[LABOR_ROLES.index("farming")] += boost * 0.8
        if wood_u < 1.5 and "woodcutting" in LABOR_ROLES:
            self.labor_bias[LABOR_ROLES.index("woodcutting")] += (1.5 - wood_u) * 0.4
        if ore_u < 1.5:
            self.labor_bias[LABOR_ROLES.index("mining")] += (1.5 - ore_u) * 0.35
        if wood_u + ore_u >= 1.5:
            self.labor_bias[LABOR_ROLES.index("crafting")] += min(0.6, 0.2 * (wood_u + ore_u))

    def set_goal(self, goal_tag: str) -> None:
        self.goal_tag = str(goal_tag)
        self.labor_bias = np.zeros(len(LABOR_ROLES), dtype=np.float64)
        if goal_tag == "water":
            self.labor_bias[LABOR_ROLES.index("operate_pump")] = 1.2
            self.labor_bias[LABOR_ROLES.index("haul_water")] = 1.0
            self.labor_bias[LABOR_ROLES.index("mining")] = 0.5
        elif goal_tag == "dig":
            self.labor_bias[LABOR_ROLES.index("mining")] = 1.3
            self.labor_bias[LABOR_ROLES.index("masonry")] = 0.9
        elif goal_tag == "defense":
            self.labor_bias[LABOR_ROLES.index("combat")] = 1.4
            self.labor_bias[LABOR_ROLES.index("crafting")] = 0.6
        elif goal_tag == "food":
            self.labor_bias[LABOR_ROLES.index("farming")] = 1.2
            self.labor_bias[LABOR_ROLES.index("foraging")] = 1.2
        else:
            self.labor_bias[:] = 0.2


def build_facet_matrix(units_facets: Sequence[UnitFacets]) -> np.ndarray:
    """Convert unit facets sequence into an (N_units, FACET_DIM) float64 matrix."""
    if not units_facets:
        return np.zeros((0, FACET_DIM), dtype=np.float64)
    return np.asarray([u.to_vector() for u in units_facets], dtype=np.float64)


def score_units(units_facets: Sequence[UnitFacets], desires: MawDesires) -> np.ndarray:
    """Standardize facets via Box-Cox + normal z-score, then compute MAW weighted sum."""
    n = len(units_facets)
    k = len(LABOR_ROLES)
    if n == 0:
        return np.zeros((0, k), dtype=np.float64)

    raw = build_facet_matrix(units_facets)
    normed = np.zeros_like(raw, dtype=np.float64)
    for col in range(raw.shape[1]):
        bc, _ = box_cox_transform(raw[:, col])
        normed[:, col] = normal_standardize(bc)

    scores = normed @ desires.facet_weights + desires.labor_bias[None, :]
    return np.nan_to_num(scores, nan=0.0, posinf=10.0, neginf=-10.0)


def optimize_labors(
    units_facets: Sequence[UnitFacets],
    desires: MawDesires,
    quotas: Optional[Dict[str, int]] = None,
    allowed_roles_per_unit: Optional[Sequence[Sequence[str]]] = None,
) -> Dict[int, str]:
    """Assign each unit index to its highest-suitability labor subject to MAW quotas."""
    n = len(units_facets)
    if n == 0:
        return {}
    scores = score_units(units_facets, desires)
    active_quotas = dict(quotas if quotas is not None else desires.quotas)

    # Sort all (score, unit_idx, labor_idx) pairs descending for stable greedy matching
    pairs: List[Tuple[float, int, int]] = []
    for u_idx in range(n):
        allowed = set(allowed_roles_per_unit[u_idx]) if allowed_roles_per_unit is not None and u_idx < len(allowed_roles_per_unit) else None
        for l_idx in range(len(LABOR_ROLES)):
            if allowed is not None and LABOR_ROLES[l_idx] not in allowed:
                continue
            pairs.append((float(scores[u_idx, l_idx]), u_idx, l_idx))
    pairs.sort(key=lambda item: item[0], reverse=True)

    assigned: Dict[int, str] = {}
    counts: Dict[str, int] = {r: 0 for r in LABOR_ROLES}
    for _, u_idx, l_idx in pairs:
        if u_idx in assigned:
            continue
        role = LABOR_ROLES[l_idx]
        cap = active_quotas.get(role)
        if cap is not None and counts[role] >= cap:
            continue
        assigned[u_idx] = role
        counts[role] += 1
        if len(assigned) == n:
            break

    # Fallback if tight quotas leave any unit unassigned
    for u_idx in range(n):
        if u_idx not in assigned:
            allowed = set(allowed_roles_per_unit[u_idx]) if allowed_roles_per_unit is not None and u_idx < len(allowed_roles_per_unit) else None
            best_l = max(
                (i for i in range(len(LABOR_ROLES)) if allowed is None or LABOR_ROLES[i] in allowed),
                key=lambda i: float(scores[u_idx, i]),
                default=int(np.argmax(scores[u_idx])),
            )
            assigned[u_idx] = LABOR_ROLES[best_l]

    return assigned
