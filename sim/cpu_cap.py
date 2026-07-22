"""Cap the game process to N CPU cores so it doesn't hog the whole box.

The heaviness is thread-pool oversubscription: PyTorch's intra-op pool and the BLAS backend
(OpenMP/MKL/OpenBLAS) each default to ALL cores, so a small sim pins every CPU. This bounds the
whole process with two levers, belt-and-suspenders:

  1. torch.set_num_threads(N)      — stop the brain's intra-op pool oversubscribing (respected at
                                     runtime, so it bites even though torch is already imported).
  2. psutil cpu_affinity([0..N-1]) — a HARD OS-level cap on EVERY thread of the process (torch,
                                     BLAS, the sim loop), so no pool can exceed N cores no matter
                                     what it thinks its own thread count is. psutil is a core dep;
                                     cpu_affinity is a no-op on the few OSes that lack it (e.g. macOS).

Also exports the BLAS/OMP thread-count env vars best-effort (fully effective only when set before
numpy/torch import, but harmless and helps any child process or lazily-initialised BLAS).

n <= 0  (or None) means NO cap — use all cores. This is a non-critical convenience: if any lever
is unavailable the game still runs, just uncapped, so failures here are swallowed by design.
"""
import os


def cap_cpu(n) -> None:
    """Pin this process to at most `n` cores. n<=0/None => no cap. Prints what it actually did."""
    if n is None or int(n) <= 0:
        return
    total = os.cpu_count() or int(n)
    n = max(1, min(int(n), total))

    # BLAS/OpenMP thread caps (best-effort; setdefault so an explicit env stays authoritative).
    for var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS",
                "NUMEXPR_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
        os.environ.setdefault(var, str(n))

    # torch intra-op pool (dynamic; effective even after import).
    try:
        import torch
        torch.set_num_threads(n)
    except Exception:
        pass

    # HARD OS-level affinity — the lever that actually bounds total core use.
    pinned = None
    try:
        import psutil
        p = psutil.Process()
        if hasattr(p, "cpu_affinity"):
            p.cpu_affinity(list(range(n)))
            pinned = n
    except Exception:
        pinned = None

    where = (f"affinity pinned to {pinned} core(s)" if pinned
             else "affinity unsupported here; torch/BLAS thread caps only")
    print(f"[cpu] capped to {n}/{total} cores ({where})")
