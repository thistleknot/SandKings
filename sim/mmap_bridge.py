"""Memory-mapped Polars + Rust/NumPy batch bridge ordered lowest caste first.

Environment manifold stays pure non-neural constants/variables; terrarium units
are stacked by caste (copper -> silver -> manager -> gold -> nous) into an mmap
float32 matrix for batched RL passes so lower-caste outcomes feed upward.
"""

from typing import Dict, List, Sequence, Tuple

import numpy as np

try:
    import polars as pl
except ImportError:
    pl = None

CASTE_ORDER: Tuple[str, ...] = ("copper", "silver", "manager", "gold", "nous")
_CASTE_RANK: Dict[str, int] = {c: i for i, c in enumerate(CASTE_ORDER)}


def weather_manifold(
    step_count: int,
    season_length: int = 400,
    sun_base: float = 1.0,
    rain_amp: float = 0.6,
    temp_amp: float = 0.5,
) -> Tuple[float, float, float, int]:
    """Deterministic seasonal weather manifold (zero RNG, non-neural environment).

    Returns (sun_level, rain_flux, temp_norm, season_idx) over Flood/Growth/Dust/Chill.
    """
    year_len = max(4, int(season_length) * 4)
    pos = int(step_count) % year_len
    season_idx = (pos // max(1, int(season_length))) % 4
    phase = 2.0 * float(np.pi) * (pos / year_len)
    sun = max(0.1, float(sun_base + 0.35 * np.sin(phase - np.pi * 0.5)))
    rain_flux = max(0.0, float(rain_amp * np.cos(phase)))
    temp_norm = float(np.clip(0.5 + temp_amp * np.sin(phase - np.pi * 0.25), 0.0, 1.0))
    return sun, rain_flux, temp_norm, season_idx


def order_rows_lowest_caste_first(rows: Sequence[Dict]) -> List[Dict]:
    """Sort unit/colony rows bottom-up by Platonic caste rank (copper -> nous)."""
    return sorted(rows, key=lambda r: _CASTE_RANK.get(str(r.get("caste", "copper")), 0))


def build_polars_state_frame(rows: Sequence[Dict]):
    """Build a Polars DataFrame ordered lowest caste first (falls back to list if no polars)."""
    ordered = order_rows_lowest_caste_first(rows)
    if pl is None:
        return ordered
    if not ordered:
        return pl.DataFrame({"caste": [], "reward": []})
    return pl.DataFrame(ordered)


def run_mmap_caste_batch(
    mmap_path: str,
    x_mat: np.ndarray,
    rewards: np.ndarray,
    w1: np.ndarray,
    b1: np.ndarray,
    w2: np.ndarray,
    b2: np.ndarray,
) -> np.ndarray:
    """Write [x | reward | out] into mmap_path, run NumPy batch pass, return outputs."""
    x_arr = np.asarray(x_mat, dtype=np.float32)
    r_arr = np.asarray(rewards, dtype=np.float32).reshape(-1, 1)
    out_dim = int(b2.shape[0])
    n_rows, in_dim, stride = _init_mmap_frame(mmap_path, x_arr, r_arr, out_dim)
    out = np.tanh(np.tanh(x_arr @ w1 + b1) @ w2 + b2)
    return _write_mmap_outputs(mmap_path, n_rows, in_dim, stride, out)


def _init_mmap_frame(
    mmap_path: str, x_arr: np.ndarray, r_arr: np.ndarray, out_dim: int
) -> tuple[int, int, int]:
    """Create/overwrite mmap frame [x | reward | out] and release Windows file lock."""
    n_rows, in_dim = x_arr.shape
    stride = in_dim + 1 + out_dim
    mm = np.memmap(mmap_path, dtype=np.float32, mode="w+", shape=(n_rows, stride))
    mm[:, :in_dim] = x_arr
    mm[:, in_dim : in_dim + 1] = r_arr
    mm[:, in_dim + 1 :] = 0.0
    mm.flush()
    del mm  # release Windows file lock before Rust opens MmapMut
    return n_rows, in_dim, stride


def _write_mmap_outputs(
    mmap_path: str, n_rows: int, in_dim: int, stride: int, out: np.ndarray
) -> np.ndarray:
    """Write output slice to mmap frame, flush, and release file handle."""
    mm_w = np.memmap(mmap_path, dtype=np.float32, mode="r+", shape=(n_rows, stride))
    mm_w[:, in_dim + 1 :] = out
    mm_w.flush()
    del mm_w
    return out


def run_mmap_caste_n_steps(
    mmap_path: str,
    n_steps: int,
    x_mat: np.ndarray,
    rewards: np.ndarray,
    w1: np.ndarray,
    b1: np.ndarray,
    w2: np.ndarray,
    b2: np.ndarray,
    lr: float = 0.01,
) -> np.ndarray:
    """Run n_steps serialized NumPy forward+RL updates over one mmap frame."""
    x_arr = np.asarray(x_mat, dtype=np.float32)
    r_arr = np.asarray(rewards, dtype=np.float32).reshape(-1, 1)
    out_dim = int(b2.shape[0])
    n_rows, in_dim, stride = _init_mmap_frame(mmap_path, x_arr, r_arr, out_dim)

    w2_cur = np.array(w2, dtype=np.float32, copy=True)
    out = np.zeros((n_rows, out_dim), dtype=np.float32)
    for _ in range(int(n_steps)):
        h = np.tanh(x_arr @ w1 + b1)
        out = np.tanh(h @ w2_cur + b2)
        if lr != 0.0:
            w2_cur += float(lr) * (h.T @ (r_arr * out))
    return _write_mmap_outputs(mmap_path, n_rows, in_dim, stride, out)
