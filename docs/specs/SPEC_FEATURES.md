# SPEC — The brain's input features: raw sparse, not hand-derived composites (the Bitter Lesson)

Status: SPEC — **L1 BLOCKED, NOT BUILT** (see "L1 RESULT" below). The raw-sparse thermometer variant failed the
FE4 mouse-gate (does not dominate the hand-derived composite), and the target is the maw-RL obs — the learner H2
measured inert in-game — so no encoding change here yields survival-lift. Held pending a re-scope to the GA-trained
Kanerva readout. Mouse: `tools/mouse_features_raw_sparse.py`.

## Governing intent (SME Bitter-Lesson critique, 2026-07-22)

"Where features live is the actual ask: neither engineered composites nor loss-side dense shaping — push them down into
raw sparse input indicators. Kill the hand-derived nonlinear features (attack-coverage maps, PST-as-designed-planes) —
exactly the knowledge you built in that the Bitter Lesson warns plateaus." Translated to DRQ: stop hand-deriving the
brain's input; feed raw sparse indicators and let the net's first affine layer learn the composites.

DRQ is already ~80% aligned: the brain is `input → ZCA whiten → Kanerva sparse code (k-of-M) → shallow readout`
(`sim/neural_hive.py`), with ZCA + Kanerva prototypes FROZEN and only the readout GA-mutated. The **Kanerva SDM sparse
code is DRQ's NNUE-halfKP-style raw-sparse representation** — the right boundary. The deviation is a hand-engineered
composite vector concatenated ONTO it.

## FE1 — The target: the hand-derived `stats` composite

`sandkings.py:2709-2730` builds a fixed-42 `stats` tensor and does `obs = torch.cat([base, stats])`, where `base` is the
Kanerva code. `stats` mixes two kinds of signal that must be SPLIT:

**KILL — hand-derived composites + authored `/K` caps** (the "PST-as-designed-planes" of DRQ; the `/20 //100 /200`
normalisations are literally the authored magic constants [[no-authored-threshold-constants]] forbids):
- `population/20`, `food/100`, `territory/200`, `kills/20`, `materials(wood)/50` — designer-chosen aggregates + caps.
- the quantised **affordance-LEVELS** (`_affordance_level(...) / _lvl` ×3) — the clearest designed nonlinear-feature
  planes; the net should learn behavioural repertoire from raw genome + outcome, not read a pre-quantised level.

**KEEP — genuine low-dim environmental PRIMITIVES** (raw signals + real "condition-on-X" priors, chess's "condition on
king"; NOT derived composites): `season phase`, `water_level`, `drought`, `flood`, `storm/hail`, keeper `wrath`.

## FE2 — The replacement: raw sparse occupancy-style indicators

Replace each KILLed aggregate with the RAW sparse signal it was summarising, and let the Kanerva readout's first affine
layer learn the composite ("large territory / contested / winning / rich"):
- **Territory / population / crowding** → raw sparse per-neighbour / per-owned-cell binary indicators around the maw
  (an occupancy patch), not a counted+capped scalar. The net learns "extent" and "contested."
- **Kills / combat success** → raw recent-encounter event indicators (sparse), not a running count / cap.
- **Materials / food** → raw presence indicators for the resources actually sensed, not `/K`-normalised stock scalars.
- **Affordance behaviour** → let it emerge from the raw genome liabilities + the survival outcome (GA), not a
  pre-quantised level plane.

**Require:** the replacement is sparse and un-normalised (no authored `/K`); any binning uses a DERIVED cut (data
median/MAD or a structural count), never a hand-picked constant. **Guarantee:** the KEEP-primitives are unchanged (the
justified prior stays). **Maintain:** obs width becomes the Kanerva code + the small primitive vector; the existing
`obs_dim` rebuild path (`sandkings.py:2733`) already handles width changes. **Assert:** no `min(x / <literal>, cap)`
survives in the observation builder.

## FE3 — What stays shallow / genetic / annealed (the rest of the Bitter Lesson)

- **Shallow value net:** keep the frozen ZCA+Kanerva + shallow readout; SPEC_BREATH's log-scaled capacity is the
  NNUE-shallow analog. Do NOT grow depth to compensate for removing composites — the sparse first layer is the learner.
- **Genetic, not within-life gradient:** the readout is improved by the GA (the compute multiplier), per
  SPEC_LONGEVITY_FITNESS's Bitter-Lesson reconciliation. Removing hand-features shifts learning INTO the GA-trained
  readout, which is exactly where it belongs.
- **Dense/shaped signals stay a training-time annealing scaffold** (antenna ANNEAL, dense-reward anneal), annealed to
  zero as generation count grows — never an input feature or an architectural bake-in.

## FE4 — Acceptance (mouse-first, L1-falsifiable)

Per [[mouse-model-testing]] + SPEC_LONGEVITY_FITNESS L1: a mouse compares **raw-sparse obs vs the hand-derived `stats`**
on mean survival (`steps_alive` / encounters-to-death) across ≥3 varied conditions (seed / crowding / resource-mix), in
≤10 min. Ship only if raw-sparse ≥ hand-derived on survival-lift (the Bitter-Lesson prediction: equal-or-better once the
net learns the composite, with the authored constants gone). Gated + byte-identical off; the full game is the final
single confirmatory check, never the debugging loop.

## L1 RESULT (2026-07-22): BLOCKED at the gate — and mis-targeted

Built the L1 mouse (`tools/mouse_features_raw_sparse.py`): a paired contextual bandit isolating the REAL
`ColonyMawRL`, comparing a raw-sparse thermometer obs vs the hand-derived `min(x/K,cap)` scalar on a
situation-dependent step target, across 4 varied conditions (range-vs-cap, seed, bins, boundary spread).

**Two honest redesigns, both FAIL the FE4 ship rule.** Best run (3000 updates): mean fraction-of-optimum
HAND 0.687 vs RAW 0.701 — a statistical tie, not domination. The saturation mechanism IS real where the
theory predicts (over-cap ×3: RAW +0.155, the discriminating structure sits above the cap where HAND is
blind) — but it is NOT robust: over-cap ×4 HAND +0.047, ×2 tie, in-cap the coarse thermometer bins
actively HURT (−0.043). Both arms learn only weakly (REINFORCE at this net/budget fits a D=7 step target
to ~22% of optimum). Per the pivot rule, two same-class results → stop patching the mouse; the naive
thermometer FE2 variant is **not validated** ⇒ per FE4's own ship rule, **do NOT implement it in-game**.
The mouse-gate did its job: it blocked a plausible-but-unproven change before it touched the game.

**The load-bearing finding (root-first):** the `stats` composite at `sandkings.py:2709-2730` feeds ONLY
`rl.act(obs)` — the maw-RL directive learner, which **H2 already measured INERT in-game**
([[frozen-fm-router-feudal-brain]]): ~4 updates/game vs the 1500–3000 the mouse needs to learn at all. A
learner that doesn't learn in-game cannot benefit from a better input encoding — so this feature change
**cannot produce in-game survival-lift regardless of encoding.** SPEC_FEATURES is aimed at a dead path.

**Re-scope (recommended):** the Bitter-Lesson "push features to raw sparse" is sound but must target the
learner that ACTUALLY moves DRQ fitness — the **GA-trained readout on the Kanerva code**, not the maw-RL
directive obs. The Kanerva code is already raw-sparse (the right boundary); the actionable Bitter-Lesson
move there is to confirm nothing hand-derived is concatenated onto the readout's input, and to keep the
readout shallow (SPEC_BREATH). The maw-RL obs cleanup is cosmetic (removes authored `/K` constants
[[no-authored-threshold-constants]] from an inert path) — worth doing for hygiene, but NOT a fitness win
and NOT L1-passing, so it does not ship under the FE4 criterion. Decision surfaced to the user.

## (a)/(b) AUDIT + DISPOSITION (2026-07-22): the fitness path is already clean — no build ships

Tested both re-scope options end to end:

**(a) GA-trained Kanerva readout input — AUDITED CLEAN.** The readout consumes only the Kanerva sparse code
(`neural_hive.py` forward: input→ZCA→Kanerva→sparse readout; nothing hand-derived concatenated). Its raw
sensory input `encode_soldier_state` (40-dim) is already the Bitter-Lesson representation: `[12:39]` is a raw
3×3×3 local voxel OCCUPANCY patch (halfKP-style), `[0:11]` raw geometry normalised by STRUCTURAL world dims,
health a raw ratio. The ONLY authored `/K` is `[39] food_stored/100.0` (neural_hive.py:528) — but it is a
constant input SCALE, and with NO frozen learned basis present the ZCA whitener is online-observing, which
provably ABSORBS a constant scale (running mean/cov). So it has ZERO behavioural effect: not a live tuning
constant in the [[no-authored-threshold-constants]] sense (that rule targets behavioural thresholds like
400/3/20), just a cosmetic pre-scale whitening nullifies. Optional one-line cosmetic removal exists (feed raw
`food_stored`, gated, byte-identical off) but it changes no behaviour — leave working code alone (surgical).

**(b) maw-RL obs cleanup — HYGIENE ON A DEAD PATH.** The thermometer failed L1 (above); a hygiene-only rewrite
that strips the `/K` caps + affordance-levels feeds the maw-RL learner H2 proved inert, so it has zero in-game
fitness effect. Its `min(x/K,cap)` caps DO saturate (real info loss) but on a learner that doesn't learn.

**Disposition: NO build ships (neither (a), (b), nor a hybrid).** The valuable result is the CONFIRMATION that
DRQ's fitness-moving path already satisfies the Bitter Lesson on all three counts — raw-sparse input (occupancy
patch), shallow readout (SPEC_BREATH), GA as the search operator (SPEC_LONGEVITY_FITNESS reconciliation). There
is nothing to fix for fitness; DRQ was already ~aligned. The only residual authored constant on the live path
(`food/100`) is behaviourally inert by whitening-invariance. This thread's output is the audit + the L1 mouse
guardrail, not a code change.

## Constants / files
- `sim/sandkings.py` (~2709-2730, the `stats` builder; ~2733 the obs_dim rebuild) — the only observation-construction
  site to change. `sim/neural_hive.py` (ZCA/Kanerva) unchanged — it is already the correct sparse boundary.
- Relates to [[no-authored-threshold-constants]] (the `/K` caps ARE the authored constants), SPEC_LONGEVITY_FITNESS
  (L1 falsifiability; genetic-not-gradient), SPEC_BREATH (shallow net), [[ml-increases-efficiency-dynamic-systems]].
