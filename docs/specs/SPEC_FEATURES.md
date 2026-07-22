# SPEC — The brain's input features: raw sparse, not hand-derived composites (the Bitter Lesson)

Status: SPEC (design-before-build). Gated → battery byte-identical off when built; baseline-on at the entrypoint
([[features-are-baseline-not-flags]]). Mouse-validated for survival-lift (SPEC_LONGEVITY_FITNESS L1) before any full run.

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

## Constants / files
- `sim/sandkings.py` (~2709-2730, the `stats` builder; ~2733 the obs_dim rebuild) — the only observation-construction
  site to change. `sim/neural_hive.py` (ZCA/Kanerva) unchanged — it is already the correct sparse boundary.
- Relates to [[no-authored-threshold-constants]] (the `/K` caps ARE the authored constants), SPEC_LONGEVITY_FITNESS
  (L1 falsifiability; genetic-not-gradient), SPEC_BREATH (shallow net), [[ml-increases-efficiency-dynamic-systems]].
