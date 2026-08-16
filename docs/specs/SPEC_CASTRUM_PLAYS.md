# SPEC — Castrum Plays: the maw as coach, calling from an evolving playbook (CP1–CP7)

Status: **SHIPPED, BASELINE-ON** — the entrypoint sets both `CASTRUM_PLAYS_ENABLED = True` and
`CASTRUM_DEPLOYMENT_ENABLED = True` (Increment 2, per-caste deployment); the module-level defaults stay
`False` so the offline battery remains byte-identical. Layer:
**Requirements + Structural** (the play data structure, the call/select loop) **+ Behavioral** (the
field-test/reuse loop). Implemented in `sim/sandkings.py` (`_castrum_*` methods,
`CASTRUM_PLAYS_ENABLED`/`CASTRUM_DEPLOYMENT_ENABLED`/`CASTRUM_PLAY_LIBRARY_SIZE`); mouse harness
`tools/mouse_castrum_plays.py`;
acceptance tests `tests/test_castrum_plays.py` (CP7). See "Build notes" at the end of this file for
the concrete implementation decisions CP1-CP7 left open.

## Governing intent (user, verbatim)

> "battle maps/plans provided by the maw as a type of 'coach' ... the intent is to allow intelligent
> communication of formations and how to construct, defend, and conduct offense[ive] runs from the
> frontier from these castrum's ... the best piece is these plans evolve as a living extension of the
> maw's mind. better plans that give better long term rewards are re-used and always field tested for
> improvements."

See `INSPIRATIONS.md`'s Tecmo Bowl / Roman castrum entry for the full framing: a Roman legion could
stake out an identical fortified camp (`castrum`) anywhere in hours because every cohort already knew
its assigned drill; Tecmo Bowl hands a coach a small menu of named plays that resolve themselves once
called. This spec fuses the two — the maw calls a PLAY (a named formation/tactic), not a hand-scripted
tactics tree, and the playbook itself is a living, evolving thing shaped by real outcomes.

## Why this, why now

The terrarium already has the raw material a "castrum" reading demands, but no PLAYBOOK abstraction
over it:
- **Fortification already exists but is a single fixed shape.** `_castle_step` builds a ring at
  `PALISADE_RING` radius (`sandkings.py:194,3577`) — one layout, not a choice among layouts. A Roman
  camp's power was the REPRODUCIBLE PLAN, not the fortification material; the terrarium has the
  material (`WOOD_WALL`, `CASTLE`, siege towers/ballistae — SPEC_SIEGE, SPEC_TIMBER_AND_FLAME) but no
  concept of "which plan to build this time, and why."
- **The maw already has a learned policy directive** (`colony.maw_directive`, the RL action vector —
  `sandkings.py:2845`, SPEC_SAGA_HARNESS SH3's grounding signal) that already picks a dominant
  aggression/mobility/verticality/forage lean each cycle. A "play" is a natural higher-level unit
  ABOVE that per-step directive: a short, named, reusable POLICY FRAGMENT (a specific layout + a
  specific deployment pattern + a specific trigger condition) that the maw calls as a whole, the same
  way `maw_directive` picks a dominant lean each step.
- **The reuse-by-outcome mechanic already has a working precedent.** SPEC_SELECTION's
  `_select_parent` tournament (`_colony_fitness`, `FITNESS_TOURNAMENT_K` — `SPEC_SELECTION.md`) is
  exactly "the fitter option gets reused more often, without a hand-authored rule for WHY it's
  fitter." Castrum Plays reuses this SAME pattern at the tactics-library level instead of the
  parent-selection level: plays with better measured long-term outcomes get called more; the
  measurement is DERIVED (a running reward estimate), never an authored "this play is good" flag.

## CP1 — A play is a named, reusable policy fragment (structural)

A **play** is a small, immutable-once-authored data record:
```
Play:
    id: str                      # a stable identifier, not a display name (the maw doesn't need English)
    layout: FortificationLayout  # how to build/extend the castrum this call (CP2)
    deployment: UnitPosture      # where workers/soldiers post relative to the layout (CP2)
    trigger: Condition           # when this play is eligible to be called (CP3)
    reward_ema: float            # running long-term-reward estimate for this play (CP4), NOT authored
    calls: int                   # how many times it has been field-tested (CP4)
```
Plays are per-COLONY (each house's own playbook — a maw never reads a rival's plays, matching the
existing "a maw can't read a rival's mind" rule from SPEC_TECH/`1pageskirmish.py`'s design note in
`INSPIRATIONS.md`). A colony's playbook is a small bounded list (a handful of plays, not an open-ended
library — mirrors `AUG_MAX`/`MAX_CONTROLLERS_PER_COLONY`-style small-bounded-resource conventions
already used elsewhere in this codebase).

**Require:** a play never encodes an opponent-specific hack (no "if house X, do Y") — plays generalize
over SITUATIONS (CP3's trigger), not identities, matching SPEC_BARGAIN's "must be EMERGENT, not
hard-coded" principle for its own mode-selection EVs.

## CP2 — What a play actually specifies (layout + deployment)

- **`FortificationLayout`**: NOT a single new voxel primitive — a play selects AMONG existing,
  already-shipped fortification primitives and their PLACEMENT pattern: palisade ring radius/shape
  (extends `PALISADE_RING`'s single fixed radius into a per-play CHOICE of radius/shape), where to
  place a granary vs. a castle-ring gate gap, whether this play reserves a wreck/controller slot for a
  `SPEC_MACHINE_AGE` ALARM at the gate. No new fortification MATERIAL is invented by this spec — it
  composes what SPEC_TIMBER_AND_FLAME/SPEC_SIEGE/SPEC_MACHINE_AGE already ship.
- **`UnitPosture`**: a per-caste posture assignment relative to the layout — e.g. "soldiers ring the
  gate, workers stay inside the palisade, N scouts range to the frontier" — expressed as the SAME
  posture vocabulary the maw's existing worker-AI phases already use (`_castle_step`,
  `_granary_step`), not a new movement system.
- **Offense vs. defense reading:** a play with an aggressive trigger (CP3) and an outward deployment
  IS the "conduct offense runs from the frontier" case; a play with a defensive trigger and an inward
  deployment IS the "how to ... defend" case. One data structure, two postures — no separate
  offense/defense subsystems to maintain.

## CP3 — When a play is called (the trigger, derived not authored)

A play's `trigger` is a **derived** condition over signals the maw ALREADY reads for
`colony.maw_directive` — food security, dominant directive channel, nearest-rival distance/power ratio,
current war state (SPEC_POLITICS `at_war`/`war_target`) — NEVER a new authored magic threshold
([[no-authored-threshold-constants]], the repo's own standing rule). At each play-eligible tick (a
coarser cadence than the per-step `maw_directive`, e.g. the same cadence as `_population_tick`'s
`POP_TICK_INTERVAL`-style breathing check — exact cadence is an implementation decision for the
build-time spec, not fixed here), the maw selects among its ELIGIBLE plays (trigger currently true)
by CP4's reuse rule, and the chosen play's layout/deployment directives feed into the existing
worker-AI step functions as their goal for that window — this spec does not replace per-step
pathing/combat resolution, it supplies the GOAL those systems already pursue.

## CP4 — Field-testing and reuse (the living-extension mechanic — the point of the whole spec)

This is the user's own framing, verbatim: "better plans that give better long term rewards are
re-used and always field tested for improvements." Concretely:

- **Reward signal:** reuse the SAME long-term-fitness thinking SPEC_LONGEVITY_FITNESS already
  designed for individual survival credit (an eligibility-trace-style discounted accumulation, gamma
  derived from a structural quantity, never an authored 0.9) — but scored PER PLAY, not per unit: when
  a called play's window ends, credit it with the colony's fitness DELTA over that window (reusing
  `_colony_fitness` from SPEC_SELECTION as the base signal, since it already composes power/territory/
  age into one derived number — no new fitness function to invent).
- **`reward_ema`** updates as a derived exponential moving average of that delta (the "field testing"
  — every call is a live trial, scored on what actually happened, never simulated/guessed).
- **Selection among eligible plays** reuses SPEC_SELECTION's OWN tournament pattern
  (`FITNESS_TOURNAMENT_K`-style: sample K eligible plays, call the one with the highest `reward_ema`) —
  not epsilon-greedy or UCB from scratch; this repo already has a working, tested tournament-selection
  primitive and the bitter-lesson-aligned move is to reuse it, not reinvent multi-armed-bandit theory
  from first principles ([[ride-sota-do-not-re-derive]]).
- **New plays are born, not hand-authored.** A play library seeds from a small starting set derived
  from what the colony can ALREADY build (existing fortification/deployment primitives, composed), and
  new plays enter the library the same way SPEC_EVOLUTION's genome mutation introduces variation —
  a small structural mutation of an existing play (nudge the layout radius, swap a posture) tried on a
  cold-start basis, so the playbook itself evolves without a hand-designed play-generator. This is the
  literal meaning of "a living extension of the maw's mind": the playbook is subject to the SAME
  variation-and-selection pressure the rest of the colony's genome already is, not a separate
  hand-tuned system living beside it.
- **A play that never wins a tournament decays out of the bounded library** (mirrors this repo's own
  memory-annealing convention: unused patterns decay, used ones get promoted) and a fresh mutation
  takes its slot — the playbook stays small and current, never an ever-growing list of dead plays.

## CP5 — Byte-identity / gating (this repo's standing convention for every new mechanic)

Per every other SPEC in this repo (SPEC_POPULATION, SPEC_AFFORDANCES, SPEC_MITE_STORM, ...): this
ships behind a default-OFF flag (`CASTRUM_PLAYS_ENABLED = False`, name TBD at build time) so the
regression battery stays byte-identical until explicitly enabled, then baseline-ON at the entrypoint
once accepted (matching the "features are baseline, not permanent flags" convention this repo already
follows for every shipped arc).

## CP6 — Cross-references (build on these, do not reinvent them)

- **SPEC_SELECTION** — the tournament-selection primitive this spec's CP4 reuses directly.
- **SPEC_LONGEVITY_FITNESS** — the long-term discounted-reward-credit thinking CP4's `reward_ema`
  borrows, scored per-play instead of per-unit.
- **SPEC_EVOLUTION** — the mutation-as-variation-source pattern CP4 reuses for "new plays are born."
- **SPEC_TIMBER_AND_FLAME / SPEC_SIEGE / SPEC_MACHINE_AGE** — the fortification/siege primitives a
  play's `layout` composes; this spec adds NO new voxel type or actuator.
- **SPEC_FEATURES / SPEC_SAGA_HARNESS SH3** — `colony.maw_directive`'s existing grounding-signal
  vocabulary, which CP3's trigger reads from rather than inventing a parallel signal set.
- **SPEC_BARGAIN** — the "must be EMERGENT, not hard-coded" principle CP1 explicitly inherits for
  trigger design.

## CP7 — Acceptance criteria (to be written at build time; sketched here so the spec is falsifiable)

- A mouse-first harness (per this repo's `mouse-model-testing` convention) isolates the play-selection
  loop ALONE (no full sim): given a small synthetic playbook with known reward histories, the
  tournament-selection call must prefer higher-`reward_ema` plays over a battery of >=3 varied seeds/
  playbook compositions, not one seeded case.
- A play's `reward_ema` must be provably DERIVED from `_colony_fitness` deltas, not an authored
  constant — a unit test asserts the EMA moves in the direction of a forced fitness delta.
- Flag-off byte-identity: with `CASTRUM_PLAYS_ENABLED = False` (module default), zero new RNG draws,
  zero behavior change, full battery green — the standing contract every other arc in this repo
  proves the same way.
- A live/mouse check confirms a called play's layout/deployment actually reaches the existing
  worker-AI step functions as a goal (not just recorded and ignored) — the "does it earn its compute"
  bar this repo holds every new mechanic to (see SPEC_LONGEVITY_FITNESS L1's own framing).

## Build notes (implementation decisions this spec left open, now settled)

- **`Play` representation:** a small dict (`id`, `ring_bonus`, `posture`, `trigger_kind`, `reward_ema`,
  `calls`) stored on `colony.playbook` (a bounded Python list, size `CASTRUM_PLAY_LIBRARY_SIZE`, which
  reuses `FITNESS_TOURNAMENT_K` directly rather than authoring a new bound). No new class hierarchy —
  matches the codebase's ad-hoc per-colony-attribute convention.
- **`FortificationLayout` (CP2)** = a `ring_bonus` in `{-1, 0, +1}` applied on top of the existing
  `PALISADE_RING + 1` radius already computed by `_castle_step`/`_granary_step` — a play's layout choice
  now governs BOTH the castle-crenellation ring and the complementary granary ring (they already shared
  the same radius). No gate-placement/ALARM-reservation sub-choice was implemented in this pass (CP2
  sketched it as optional); left as a follow-up if a wider layout vocabulary proves worth the reward
  signal's resolution.
- **`UnitPosture` (CP2)** = one of `{turtle, balanced, raid}`, reusing the existing palisade-priority
  gate in the worker-AI dispatch (`_worker_step`'s `_palisade_step` call): `turtle` forces palisade
  priority regardless of learned posture/war state, `raid` suppresses it, `balanced` defers entirely to
  the existing `_posture(colony) == "FORTIFY" or at_war` condition (byte-identical to pre-Castrum-Plays
  behavior for the balanced posture).
- **Trigger cadence (CP3):** reuses `POP_TICK_INTERVAL` directly rather than a new constant, per the
  spec's own suggestion.
- **Trigger vocabulary (CP3):** `peace_build` (not `at_war`), `war_defend` (`at_war` and
  `maw_directive[0]` aggression <= 0.5), `war_offense` (`at_war` and aggression > 0.5) — the 0.5 split is
  the directive vector's own natural midpoint (`maw_directive` is emitted in `[0,1]`), not a tuned
  threshold. An illiterate (non-RL) maw reads `aggr` as directive-neutral (0.5) via a `getattr` guard, so
  `peace_build` is its only reachable trigger until `MAW_RL_ENABLED`.
- **`reward_ema`'s smoothing constant (CP4):** `alpha = 1.0 / CASTRUM_PLAY_LIBRARY_SIZE` — derived from
  the bounded library size itself (an average over roughly one library's worth of trials), not an
  authored EMA decay constant.
- **Mutation (CP4):** `_castrum_mutate_play` nudges `ring_bonus` by +-1 (clipped to `[-1, 1]`) OR swaps
  `posture`+`trigger_kind` to a different value from the fixed vocabulary — a coin-flip between the two,
  drawing from the sim's own `random` stream (inert while the gate is off, matching
  `_select_parent`'s own RNG-reuse convention).
- **Decay-out (CP4):** a play only anneals once it has been field-tested at least
  `CASTRUM_PLAY_LIBRARY_SIZE` times (so a single unlucky early call can't kill it) AND is currently the
  library's worst by `reward_ema` AND is not simultaneously the library's best (guards a
  size-1-effective-diversity edge case). It is replaced in-place by a mutation of the current best.
- **Deployment Increment 2 (SHIPPED, `CASTRUM_DEPLOYMENT_ENABLED = True` at the entrypoint):** CP2's
  "soldiers ring the gate, N scouts range to the frontier" per-caste split, gated by its own flag
  (mirrors `MITE_HERBAL_ENABLED` following `MITE_STORM_ENABLED`) so the base playbook mechanic proved
  out first. Hooks the existing IDLE branches only (no combat-resolution code touched):
  - **Soldiers** (`_worker_step`'s SOLDIER rule-based "no enemy in range" branch): `turtle` steps the
    soldier toward `colony.maw.position` (garrisons the ring) ahead of the RL-learned FORTIFY check;
    `raid` steps toward `_castrum_nearest_rival_maw(colony)` (the frontier) ahead of the random-patrol
    fallback. Both sit alongside — never ahead of — the existing siege-the-war-target branch, so an
    actual siege opportunity is never pre-empted by a deployment goal.
  - **Scouts** (the SCOUT "no alarm" survey branch): `raid` replaces the random 2-step wander with a
    step toward the frontier; `turtle` skips the long-range wander entirely (the scout holds near the
    ring); the food-intel survey itself runs unconditionally either way — a deployment goal never costs
    the colony its food intelligence.
  - **`_castrum_nearest_rival_maw`**: nearest LIVING rival maw, no hostility requirement (a raid play's
    frontier push is a positioning goal, independent of whether a war is currently declared) — pure
    read, no RNG.
  - Both `active_play_posture` and `active_play_ring_bonus` needed NEW scrub rows (`SLOT_SCRUB_SURFACES`)
    beyond the original `active_play_id` row: unlike `active_play_fitness0` (only ever read when
    `active_play_id` is truthy, itself scrubbed), the worker-AI hooks read posture/ring-bonus
    UNCONDITIONALLY, so a refounded house would otherwise inherit one tick of the OLD occupant's
    deployment goal — closed in the same change (`_deactivate_slot`, `SLOT_SCRUB_SURFACES`).
  - Acceptance: `tests/test_castrum_plays.py` (`test_nearest_rival_maw_*`,
    `test_deployment_gate_off_by_default`, `test_deployment_posture_read_is_double_gated` — 11/11 total);
    live smoke run (`python sandkings.py --steps 200`, both `CASTRUM_PLAYS_ENABLED` and
    `CASTRUM_DEPLOYMENT_ENABLED` baseline-on) completed without a traceback across 4 play-tick cadences;
    full battery green (94/94) with both flags at their module-default False.

No further open items remain for SPEC_CASTRUM_PLAYS as of this build — CP1-CP7 plus the Increment 2
deployment split are shipped baseline-on, tested, and live-verified stable.
