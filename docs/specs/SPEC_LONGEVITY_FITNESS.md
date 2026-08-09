# SPEC — Online longevity fitness (eligibility traces) + two-tier survival objective + feature-lift measurement

Status: SPEC (design-before-build). Gated → battery byte-identical off when built. Formalizes the keeper's direction
(2026-07-19): measure whether features add value in terms of a spawn's SURVIVAL, track the longevity RL objective
ONLINE (no future-state prediction), and split the objective by whether a unit can propagate its genes.

## Bitter-Lesson reconciliation (2026-07-22) — DE-SCOPE the within-life gradient learner

An SME's Bitter-Lesson critique of an alpha-beta chess engine translates directly here and CORROBORATES this
session's H2 measurement (within-life maw-RL is inert; the GA is what moves fitness [[frozen-fm-router-feudal-brain]]).
Mapping: chess's **alpha-beta search = compute multiplier** ↔ DRQ's **GA (evolution) = the policy-improvement
operator**; "don't add a policy head / actor-critic / DQN when the search is your improvement operator" ↔ don't build a
**within-life gradient LEARNER** when the GA already improves the controller.

**Caveat (where the analogy breaks):** chess has *search at inference*, so a policy head is redundant; DRQ has **no
inference-time search** — the brain IS the inference-time controller and must exist. So the correction is NOT "drop the
actor," it is "the actor exists but is improved **genetically (GA)**, not by a within-life gradient update."

Therefore, the "Architecture: ACTOR-CRITIC" and L2/L3 sections below are **AMENDED**:
- **KEEP L1** unchanged — feature-lift measurement IS the Bitter Lesson operationalised ("a feature that can't show
  survival lift isn't earning its compute").
- **KEEP** the per-lineage decaying-cumulative-log-lifespan as the GA's **fitness / selection anchor** (the outcome
  anchor = drq's TDLeaf-outcome analog), and the **eligibility trace ONLY as a within-life credit-assignment
  MEASUREMENT** feeding feature-lift and selection.
- **PARK / DROP the within-life online AC(λ) LEARNER** (spawn = a fast within-life gradient actor; two-timescale;
  A3C pooling; staleness monitor). The spec's own two-timescale GUARD already concedes a slow critic is safe *only if
  pre-evolved-accurate* — take that to its conclusion: the controller stays a **fixed, GA-evolved warm-start**
  within-life; no from-zero within-life gradient learner. This removes the "redundant DQN machinery" the Bitter Lesson
  warns against and matches H2's measured inertness. Read the AC(λ) design below as PARKED-for-reference, not the build.

## The load-bearing question (and its grounded answer)

**"Can we measure fitness / gene-propagation online, without predicting future states (MCTS/minimax need rollouts)?"**
Yes — **eligibility traces (TD(λ))** are exactly the online, model-free credit-assignment mechanism for a DELAYED
outcome. [empirical:cited — Sutton & Barto, `~/Documents/wiki/data science/` RL book] The trace
`e_t = γλ·e_{t-1} + x_t` (x_t = the features/genes active this step) decays credit backward over recent activity; when
the terminal signal arrives (death, or reproduction) a single update credits everything the trace still holds. No
lookahead, no future simulation — the online surrogate for MCTS-style credit assignment.

## Two-tier objective (the keeper's split) — TWO axes of decay

There are two DIFFERENT decays, on two different time axes — do not conflate them:

- **Common spawns → raw within-life survival count.** Fitness = `steps_alive` (undiscounted longevity of ONE life).
  The honest objective for a unit that will never propagate: live longer. Already tracked (`brain_layer.steps_alive`).
  Within-life credit assignment to the genes/features that kept it alive uses the eligibility trace (TD(λ), above).

- **Maw-propagators → a per-lineage DECAYING AGGREGATE OF LIFESPANS (across generations).** The keeper's refinement
  (2026-07-19): the decay is ACROSS successive lives, not within one. Each time a lineage member dies, fold its
  lifespan into a running lineage score carried on the maw/genome:
  ```
  V_lineage  <-  gamma * V_lineage  +  log(1 + lifespan)
  ```
  - **Discounted CUMULATIVE (not an average):** it SUMS across generations, so a persistent lineage scores HIGHER than
    any single lifespan (what the keeper wants) — an EMA/average could not exceed its max term.
  - **gamma < 1 discounts OLDER lifespans**, so recent generations matter more and the sum stays bounded
    (`<= log(1+L_max)/(1-gamma)`) — controls the exploding-gradient the keeper flagged.
  - **log-compression** of each lifespan further bounds any single runaway life's contribution.
  This is the "who's cumulative/EMA over lifespans is highest" measure — online (O(1) per death), cross-generational,
  no future-state prediction. It complements the existing neural-fold-of-top-performers path (which folds the best
  within-life brains up into the maw).

## What each mechanism reaches (the two axes, named)

- **Eligibility trace (within one life):** credits the genes/features that kept THIS unit alive — fast, online, cheap.
- **Per-lineage decaying aggregate (across lives):** the keeper's insight — the multi-generational "do they spread
  genes" signal IS reachable online, via a recursive decaying cumulative of lifespans carried on the lineage. Not a
  TD trace, but the same recursive/decaying/online spirit, one axis up. So the earlier "traces can't reach across
  generations" is TRUE of within-life traces but NOT of the lineage aggregate — the lineage score is the online
  cross-generational measure, and the GA's selection still rides on top of it.

## The baseline MUST be state-value V(s), not a scalar reward-mean (corpus-grounded, MEASURED 2026-07-19)

The RAG corpus (data-science-skills: actor-critic-method / gradient-bandit / reward-baseline) confirms a policy-gradient
update needs a **baseline** for variance reduction. This design's baseline is exactly the **critic's V(s)** — the
advantage `δ = r + γV(s') − V(s)` centers each update on the state's own value. That is the RIGHT baseline.
- **A scalar running-mean baseline is WRONG here** — proven by measurement: bolting an EWMA reward-mean onto the
  antenna's REINFORCE tripled friendly fire in-game (0.37→1.22/step) because the antenna's rewards are ASYMMETRIC
  (correct kin-restraint pays only +0.5, which sits below the running mean → restraint becomes negatively reinforced →
  more mis-fires). Reverted. The lesson: a per-STATE value baseline (the critic) subtracts the right reference for each
  situation; a single scalar mean mis-centers asymmetric per-action rewards. So the baseline lives in the critic, not
  as a scalar on any actor.

## Feature-lift measurement (does a feature ADD VALUE?)

Because survival is the online reward, every feature becomes falsifiable against it: **A/B the feature's gate and
compare survival curves** — does feature-ON (or calibrated-vs-defective) raise mean `steps_alive` / propagation rate?
- First target: the ANTENNA ([[skirmish-antenna-shipped]]). Claim to test: a well-calibrated antenna EXTENDS survival
  (fewer self/kin losses to friendly fire, better foe-detection) → measurable lift on `steps_alive`. Mouse first
  ([[mouse-model-testing]]): antenna-on vs antenna-off survival, and calibrated vs defective-band survival.
- This is the general contract going forward: a feature that cannot show survival lift is not earning its compute
  ([[balance-objective-computational-efficiency]], [[ml-increases-efficiency-dynamic-systems]]).

## Architecture: ACTOR-CRITIC, reuse not rebuild (keeper direction, 2026-07-19)

Do NOT build a new net. Recast the existing PEFT-style stack as online actor-critic with eligibility traces — the
keeper's insight that the trace idea and actor-critic are the SAME algorithm (AC(λ)).

- **Spawn = ACTOR.** The existing per-unit PEFT readout adapter (SoldierLayer over the frozen Kanerva/ZCA linear+binary
  features) becomes the policy π(a|s). **Shared PER SUBSPECIES** (soldier/worker/scout, or genetic sub-species), NOT
  per-unit: this (a) pools every member's steps into ONE net → hundreds of updates/step, escaping the H2 update-
  starvation that made per-unit maw-RL inert ([[frozen-fm-router-feudal-brain]]); (b) collapses 135 tiny per-unit
  forwards into ONE batched forward (solves the neural-forward batching cost); (c) "1 degree of dynamic RL locally,
  dispersed" — cheap.
- **Maw = CRITIC.** The maw brain estimates V(state) = expected longevity return. **Two-timescale:** the critic evolves
  SLOWLY (GA across generations — the frozen-within-life warm-start that already exists), the actor adapts FAST
  (within-life, local). Heavy value-learning is genetic; the cheap local update is the actor. This is the split H2
  demanded (within-life RL is only viable when cheap + aggregated).
  - **GUARD — a slow critic must be ACCURATE, not slow-LEARNING (corpus-grounded 2026-07-20).** The DS corpus
    (`actor-critic-method`, `two-timescale`, `Nonstationary Environment Problem`) is explicit: standard two-timescale
    actor-critic (Konda–Tsitsiklis) puts the **critic on the FASTER timescale**, because "a critic that learns much
    slower than the actor yields a stale, misleading baseline." That directly tensions the "critic evolves SLOWLY"
    framing above. Resolution: the maw-critic may be slow ONLY because it is a **pre-evolved, already-accurate** value
    function (the GA warm-start is a converged V, not a from-zero learner). If instead the critic must LEARN within a
    life, it MUST track at least as fast as the actor. **The population is multi-agent and therefore NONSTATIONARY**
    (`Nonstationary Environment Problem`: other colonies co-adapt, so V(s) drifts) — a from-zero slow critic is stale
    exactly when it matters most. **Ship L2/L3 with a critic-TD-error staleness monitor**; if `mean|δ|` trends up
    (not down) the baseline is stale and the critic rate must rise. This is the measured Finding-2 lesson, now named.
- **Shared-per-subspecies actor = A3C-style asynchronous shared updates (corpus, `Asynchronous Parameter Updates`).**
  Pooling every subspecies member's within-life steps into ONE shared actor that each unit updates asynchronously is
  the A3C pattern: many cheap workers → one shared policy → hundreds of updates/step, escaping the H2 update-starvation.
  The corpus treatment is the reference for the update/synchronization contract to follow during decomposition.
- **AC(λ) is the mechanism.** The critic's TD error `δ = r + γV(s') − V(s)` IS the advantage that trains the actor;
  both carry eligibility traces. The within-life longevity credit (above) and actor-critic are one algorithm, not two.
  The per-lineage decaying-cumulative-log-lifespan is the critic's CROSS-generational target / the maw's fitness.
- **Drop the fixed 85/15 blend.** It is a magic constant ([[no-authored-threshold-constants]]) AND unnecessary under
  actor-critic: the maw influences the actor via VALUE (the advantage signal), not a hardcoded 0.85 action mix.
  TRADE-OFF to own: top-down hive COORDINATION must then re-emerge from the shared critic + shared per-subspecies
  policy rather than an explicit queen-command blend. Accepted bet; verify coordination survives in the mouse/game.

## Design constraints

- **No authored constants** ([[no-authored-threshold-constants]]): the within-life λ (trace decay), the within-life γ,
  AND the cross-generational lineage γ must all be DERIVED, not hand-tuned. Candidates: the lineage γ from a real
  horizon such as the expected reproduction interval or a genome trait (e.g. `patience`); log-base from a structural
  quantity. Resolve during decomposition; never ship a magic 0.9. The `log(1+·)` compression is a shape, not a tuned
  number.
- **Gated + byte-identical off**; baseline-on at the entrypoint ([[features-are-baseline-not-flags]]).
- **Cheap/online**: one trace vector per unit, O(features) update per step — no rollouts, no replay buffer.

## Increments (each mouse-gated)

> **BUILD NEXT: L2.** L1 landed (below) — the antenna clears the survival bar. L2/L3 are next and must carry the
> two-timescale staleness guard above and the no-authored-constants rule (derived γ/λ, not a hand-tuned 0.9).

- **L1 (BUILT + PASSED, 2026-07-25):** the feature-lift **mouse** — measures antenna survival lift (calibrated vs
  defective band, vs the omniscient ceiling) in an ISOLATED accelerated harness, not the full game.
  - **Mouse-first, per [[mouse-model-testing]].** The full game is NEVER the test loop. L1 is
    `tools/mouse_antenna_lift.py`, a standalone harness (sibling of `tools/mouse_antenna.py` /
    `tools/mouse_antenna_cull.py`) that instantiates ONLY the real antenna component (the same
    `_antenna_decide` encode/genetic-prior/Boltzmann logic, constants mirrored and guarded by
    `tests/test_antenna_mirror.py`) and runs units through a controlled stream of lethal foe/kin encounters. It does
    NOT construct `SandKingsSimulation`.
  - **Measures a scale-INVARIANT survival quantity**: mean **encounters-to-death**, normalized to [0,1] by a fixed
    horizon (`N_ENC=24`) — chosen over fraction-alive-at-N because the latter saturates near 0 over a long lethal
    horizon and can't separate a good band from a mediocre one.
  - **L1 RESULT:** `tools/mouse_antenna_lift.py`, 3 arms (omniscient / calibrated / defective) x 4 conditions (two
    spread-foe seeds, one off-manifold CROWDED-foe stress case, one foe spacing at the shipped game's actual
    signature geometry — `own ± ANTENNA_COMB`, since in-game colony signatures sit at
    `(colony_id % SIGNATURE_PEGS)/(SIGNATURE_PEGS-1)`). LIFT (calibrated − defective) positive in all 4 conditions,
    mean **+0.14**, clearing its own cross-condition dispersion (std 0.11) — a derived pass bar, not an authored
    threshold. COST (omniscient − calibrated) +0.84 — the realism price of a settled genetic-instinct band versus a
    free perfect oracle. **Verdict: L1 passes — the antenna earns its compute; proceed to L2.**
  - Two lessons carried into L2: (a) fraction-alive-at-N saturates — encounters-to-death is the metric that survives
    into any later online-trace measurement; (b) calibration must stay non-lethal (protected warm-up) or exploratory
    mis-fires swamp the settled-discrimination signal L2's trace is meant to credit.
  - **`tools/lift_antenna_survival.py` (full-game A/B) is DEMOTED to a later, single confirmatory check** — the
    final in-game validation AFTER the mouse verdict, never the debugging loop ([[mouse-model-testing]]). Not yet
    run as part of L1; scheduled before L2 ships to the live game.
- **L2 (AMENDED — measurement, not a gradient learner):** a per-spawn online survival **eligibility trace** over
  `steps_alive` that CREDITS the genes/features that kept a unit alive, folded into the **GA's fitness score** (not an
  online policy-gradient update on a within-life actor). Derived γ/λ. This keeps the cheap online credit signal H2's
  budget allows while dropping the inert within-life learner.
- **L3:** the two-tier split — the per-lineage decaying cumulative of log-lifespans `V ← γ·V + log(1+lifespan)` carried
  on the maw/genome for propagators, raw within-life count for common spawns; wired into **GA selection/fold** (the
  fitness anchor); derived γ. UNCHANGED by the de-scope — this was always a selection target, not a within-life learner.
- **PARKED (not on the build path):** the online AC(λ) actor-critic *learner* (§ "Architecture: ACTOR-CRITIC"). Kept
  for reference; revisit only if a mouse ever shows within-life gradient RL earns survival-lift over the GA warm-start.

## Provenance

Keeper's direction 2026-07-19: "measure features in terms of lift ... spawn's survival rate ... how long do they
actually survive, and do they spread their genes ... can we do this online ... eligibility traces that track the RL
objective of longevity ... only some propagate their genes ... maws have an additional (decaying) survival function."
Grounds in TD(λ)/eligibility traces (Sutton & Barto). Relates to [[frozen-fm-router-feudal-brain]] (survival is the maw
objective; within-life RL is update-starved — traces are the cheap online signal that fits that budget),
[[comprehension-drives-rl-cultural-evolution]], [[skirmish-antenna-shipped]].
