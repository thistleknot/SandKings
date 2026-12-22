# Lessons learned

Recovered 2026-12-21; historical results, not newly rerun.

- State: long lethal horizons saturate fraction-alive. Action: measure encounters-to-death after nonlethal calibration. Outcome: antenna lift averaged +0.14 across four conditions. Law: select a non-saturating survival measure. Source: `goals.md`, `tools/mouse_antenna_lift.py`.
- State: scalar reward baseline mis-centered asymmetric antenna rewards. Action: use the critic value as baseline. Outcome: scalar alternative reportedly tripled friendly fire and was reverted. Law: validate baselines against reward geometry. Source: `goals.md`.
- State: predator variant damped to a fixed point or depleted prey. Action: compare bounded dynamics. Outcome: variant rejected. Law: require measured ecological value before adding a predator. Source: `progress.md`.
- State: the random codebook produced collapsed encodings. Action: fit a frozen learned basis. Outcome: effective rank 1.48 to 3.57 in the reported experiment. Law: measure representation discrimination and downstream impact separately. Source: `progress.md`, `tests/test_learned_basis.py`.
