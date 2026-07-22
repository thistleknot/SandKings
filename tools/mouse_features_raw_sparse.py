"""MOUSE MODEL (SPEC_FEATURES FE4, L1-falsifiable) — raw-sparse obs vs the hand-derived capped composite.

Principle (test-in-mice): isolate the REAL ColonyMawRL and ask the ONE question SPEC_FEATURES turns on —
does feeding RAW SPARSE indicators (and letting the policy's first affine layer learn the composite) do
>= as well as feeding the pre-computed HAND-DERIVED `min(x/K, cap)` composite the current code bolts onto
the Kanerva code (`sandkings.py:2709-2730`)?

The honest mechanism under test (NOT an instance, a general property): the authored `/K` cap SATURATES.
`min(x/20, 2.0)` maps every population >= 40 to the same 2.0 — two very different situations become one
observation, and no downstream net can recover the distinction. A raw sparse thermometer code over the
true range keeps them apart, so the policy can learn a situation-dependent optimum the capped composite
literally cannot represent. Where the dynamic range stays within the cap, the two TIE (the cap loses
nothing). That asymmetry IS the Bitter-Lesson prediction: raw-sparse >= hand-derived, strictly better once
the situation exceeds the designer's cap.

Fairness (no rigging): identical learner (lr, gamma, warm-start), identical update budget, and the SAME
paired draws of the latent situation fed to both arms. Bins are placed by a DERIVED cut (evenly across the
harness's known draw range — a structural fact, not an authored threshold). Varied across >=3 conditions
(seed / dynamic-range-vs-cap / target shape / bin count) so the gate verifies the RULE, not one case.

Reads out per condition: mean fraction-of-optimum (deterministic eval) for HAND vs RAW, and a verdict.
Ship rule (FE4): RAW >= HAND on mean fraction-of-optimum across the conditions (strictly better where the
range exceeds the cap). A single passing case is noise — the battery is the gate.
"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "sim"))
import numpy as np, torch
import maw_brain as mb

D = mb.MAW_DIRECTIVE_DIM
UPDATES = 3000                      # 2x the maw_rl budget so BOTH arms reach ceiling (else noise masks the gap)
# For the STEP target d*∈{0.1,0.9} a constant-0.5 policy scores 1-E|0.5-d*| = 1-0.4 = 0.60 (NOT 0.75, which
# was the stale value for the earlier RAMP target). An arm must beat ~0.60 to count as LEARNING at all.
CONST_BASELINE = 0.60


def target_directive(s_norm, phases, cap_norm):
    """Optimal directive d*(s) in (0,1)^D — a per-dim STEP whose boundary lives in [cap_norm, 1.0], i.e.
    ABOVE the point where the hand-derived cap saturates. This is deliberate: the discriminating structure
    is placed where HAND is provably blind (all s>cap map to one obs value -> one output), so the KNOWN
    saturation mechanism is actually exercised. RAW's non-saturating code can still separate those bands.
    `phases` gives per-dim boundaries spread across [cap_norm,1]; a step (not a ramp) maximally exposes the
    information the cap erases. This tests the RULE (saturation loses high-range info), not one curve.
    """
    out = np.empty(D, dtype=np.float32)
    for j in range(D):
        b = cap_norm + (1.0 - cap_norm) * phases[j]    # boundary in the ABOVE-cap band
        out[j] = 0.9 if s_norm >= b else 0.1
    return out


def hand_obs(s_true, cap_x, cap_val):
    """The current hand-derived composite: a single saturating scalar min(s_true/cap_x, cap_val).

    This is exactly the `min(len(units)/20, 2.0)` family at sandkings.py:2709-2730 — the authored /K cap
    that SPEC_FEATURES kills. Returned as a length-1 obs (the composite the designer pre-computed)."""
    return np.array([min(s_true / cap_x, cap_val)], dtype=np.float32)


def raw_obs(s_true, s_max, nbins):
    """Raw sparse thermometer occupancy code of s_true over [0, s_max] (DERIVED even cuts, no authored
    constant). bin k = 1 if s_true >= edge_k. Sparse, monotone, non-saturating — the policy's first affine
    layer can map it to any monotone situation-dependent optimum. This is the FE2 replacement in miniature.
    """
    edges = np.linspace(0.0, s_max, nbins + 1)[1:]     # right edges; cut derived from the harness range
    return (s_true >= edges).astype(np.float32)


def run_arm(encode, obs_dim, seed, s_max, phases, cap_norm):
    """Train the REAL ColonyMawRL on the contextual bandit with a given obs encoder; return mean
    fraction-of-optimum over a deterministic eval sweep. `encode(s_true)->obs_vec` is the arm under test."""
    torch.manual_seed(seed); np.random.seed(seed)
    warm = torch.full((D,), 0.5)                        # identical neutral warm-start for both arms
    rl = mb.ColonyMawRL(obs_dim=obs_dim, warm_start=warm)
    rng = np.random.RandomState(seed + 1)               # the SHARED situation stream (paired across arms)
    c = 0
    while rl.updates < UPDATES and c < UPDATES * mb.MAW_UPDATE_EVERY * 4:
        s_true = float(rng.uniform(0.0, s_max))
        s_norm = s_true / s_max
        obs = torch.as_tensor(encode(s_true), dtype=torch.float32)
        d = rl.act(obs).reshape(-1)[:D].numpy()
        dstar = target_directive(s_norm, phases, cap_norm)
        r = float(1.0 - np.mean(np.abs(d - dstar)))     # in ~[0,1]; optimum ~1.0
        rl.observe_reward(r)
        c += 1
    # deterministic eval across an even sweep of the FULL situation range (no exploration noise)
    fracs = []
    for s_norm in np.linspace(0.02, 0.98, 40):
        s_true = s_norm * s_max
        obs = torch.as_tensor(encode(s_true), dtype=torch.float32)
        with torch.no_grad():
            d = torch.sigmoid(rl.policy.net(obs)).reshape(-1)[:D].numpy()
        dstar = target_directive(s_norm, phases, cap_norm)
        fracs.append(1.0 - float(np.mean(np.abs(d - dstar))))
    return float(np.mean(fracs))


# ---- >=3 varied conditions: range-vs-cap, seed, bin count, boundary spread (teach the rule not the instance) ----
CAP_X, CAP_VAL = 20.0, 2.0                              # the sandkings.py population cap: saturates at s=40
SAT_S = CAP_X * CAP_VAL                                 # true situation value where HAND saturates (=40)
CONDS = [
    dict(name="in-cap    step", seed=0, s_max=36.0,  nbins=12, spread=(0.15, 0.85),
         note="range<=cap -> HAND sees everything -> expect TIE"),
    dict(name="over-cap  x3",   seed=1, s_max=120.0, nbins=16, spread=(0.10, 0.90),
         note="range=3x cap -> 2/3 of range invisible to HAND -> expect RAW>HAND"),
    dict(name="over-cap  x2",   seed=2, s_max=80.0,  nbins=10, spread=(0.20, 0.80),
         note="different range+seed+bins -> RAW>=HAND"),
    dict(name="over-cap  x4",   seed=3, s_max=160.0, nbins=20, spread=(0.05, 0.95),
         note="range=4x cap -> most structure above the cap -> RAW>>HAND"),
]

print("MOUSE — SPEC_FEATURES FE4: raw-sparse obs vs hand-derived capped composite (real ColonyMawRL)")
print(f"learner: MawPolicy Linear->Tanh->Linear, lr={mb.MAW_LR}, updates={UPDATES}, D={D}")
print(f"hand cap: min(s/{CAP_X:.0f}, {CAP_VAL:.0f})  (== sandkings.py population composite; saturates at s={SAT_S:.0f})")
print(f"const-0.5 policy floor ~= {CONST_BASELINE:.2f}; an arm must beat it to count as LEARNING\n")
print(f"{'condition':<18} {'HAND':>7} {'RAW':>7} {'d(RAW-HAND)':>12}  verdict")
rows = []
for cfg in CONDS:
    lo, hi = cfg['spread']
    phases = np.linspace(lo, hi, D).astype(np.float32)       # per-dim step boundaries within the above-cap band
    cap_norm = min(SAT_S / cfg['s_max'], 0.95)               # where HAND saturates, in [0,1]; clamp so in-cap still steps
    h = run_arm(lambda s: hand_obs(s, CAP_X, CAP_VAL), 1, cfg['seed'], cfg['s_max'], phases, cap_norm)
    r = run_arm(lambda s: raw_obs(s, cfg['s_max'], cfg['nbins']), cfg['nbins'], cfg['seed'], cfg['s_max'], phases, cap_norm)
    delta = r - h
    verdict = "RAW wins" if delta > 0.01 else ("tie" if abs(delta) <= 0.01 else "HAND wins")
    rows.append((cfg, h, r, delta, verdict))
    print(f"{cfg['name']:<18} {h:>7.3f} {r:>7.3f} {delta:>12.3f}  {verdict}   ({cfg['note']})")

mean_h = float(np.mean([h for _, h, _, _, _ in rows]))
mean_r = float(np.mean([r for _, _, r, _, _ in rows]))
raw_never_worse = all(d >= -0.01 for _, _, _, d, _ in rows)
raw_wins_over_cap = all(d > 0.01 for cfg, _, _, d, _ in rows if 'over-cap' in cfg['name'])
raw_learns = mean_r >= CONST_BASELINE                   # sanity: RAW actually learned (beats constant-0.5)
ship = raw_never_worse and raw_wins_over_cap and mean_r >= mean_h and raw_learns

print(f"\nmean fraction-of-optimum:  HAND {mean_h:.3f}   RAW {mean_r:.3f}   (const-0.5 floor ~{CONST_BASELINE:.2f})")
print(f"L1 gate (FE4): RAW learns (>floor) AND never worse (>=-0.01) AND strictly wins over-cap AND mean(RAW)>=mean(HAND)")
print(f"VERDICT: {'SHIP — raw-sparse >= hand-derived, strictly better past the cap (Bitter-Lesson holds)' if ship else 'DO NOT SHIP — hand-derived not dominated'}")
sys.exit(0 if ship else 1)
