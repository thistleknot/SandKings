# Recovered requirements

Brownfield recovery: 2026-12-21. Sources: `docs/specs/SPEC_INDEX.md`, `objective.md`, `goals.md`; these are recovered intent, not fresh acceptance results.

## Overview & scope
Sand Kings is a closed terrarium simulation bootstrapped from DRQ, combining living ecology, colony intelligence, keeper interaction and observable gameplay.

## Functional Requirements
- REQ-001 (Terrarium): WHEN the simulation runs, the system SHALL maintain a closed terrarium with terrain and colonies.
- REQ-002 (Foraging): WHEN units seek food, the system SHALL support gathering and feeding.
- REQ-003 (Combat): WHEN hostile units encounter one another, the system SHALL resolve combat.
- REQ-004 (Respawn): WHEN a colony falls, the system SHALL support slot refill and respawn.
- REQ-005 (Keeper): WHEN the keeper intervenes, the system SHALL provide hands and gifts that affect the world.
- REQ-006 (Awareness): WHEN a colony breaches the glass, the system SHALL permit keeper-directed awareness.
- REQ-007 (Breakout): WHEN a breach succeeds or the keeper opens the door, the system SHALL enable escape.
- REQ-008 (Enlightenment): WHEN a colony escapes, the system SHALL enable the post-escape intelligence progression.
- REQ-009 (Evolution): WHEN a new lineage is selected, the system SHALL apply genetic selection and mutation.
- REQ-010 (Learning): WHEN the learning allocation is configured, the system SHALL support the intended 85:15 maw-to-spawn RL allocation.
- REQ-011 (Topology): WHEN NEAT is enabled, the system SHALL evolve readout connectivity while learning weights.
- REQ-012 (Breath): WHEN breathing capacity is enabled, the system SHALL support evolvable neural capacity.
- REQ-013 (Longevity): WHEN survival fitness is measured, the system SHALL support survival and lineage fitness evidence.
- REQ-014 (Currency): WHEN colonies exchange value, the system SHALL support transferable grains.
- REQ-015 (Labor): WHEN labor value is credited, the system SHALL support the laborer and extractor value split.
- REQ-016 (Subjugation): WHEN a colony captures labor by force, the system SHALL support coercion and defiance.
- REQ-017 (Wages): WHEN colonies trade factors peacefully, the system SHALL support wage bargaining.
- REQ-018 (Bargain): WHEN a colony selects an inter-colony relation, the system SHALL support comparison of annihilation, force and wage extraction.
- REQ-019 (Politics): WHEN colonies interact, the system SHALL support trust, truces and betrayal.
- REQ-020 (Dynasties): WHEN houses change or respawn, the system SHALL track house identity and history.
- REQ-021 (Population): WHEN population changes, the system SHALL support succession and population breathing.
- REQ-022 (Madness): WHEN neglect accumulates, the system SHALL support house extinction without breaking slot refill.
- REQ-023 (Castrum): WHEN castrum plays are enabled, the system SHALL support evolved formations and deployment.
- REQ-024 (Codex): WHEN a colony reads a lesson, the system SHALL support disposition changes from the corpus.
- REQ-025 (Tongue): WHEN a colony processes language, the system SHALL support comprehension and keeper dialogue.
- REQ-026 (FOL Tongue): WHEN a colony communicates structured propositions, the system SHALL support subject-predicate-object triplets and qualifiers.
- REQ-027 (Dashboard): WHEN a keeper uses the console, the system SHALL provide dashboard and interaction views.
- REQ-028 (Live view): WHEN a keeper opens the viewer, the system SHALL render the terrarium and its status.
- REQ-029 (Layout): WHEN simulation modules are organized, the system SHALL follow the repository layout contract.
- REQ-030 (Placebo gate): WHEN an optional feature is disabled using its applicable ENABLED flag, the system SHALL preserve the baseline byte-identically.
- REQ-031 (Colony claim evidence): WHEN colonies form, transmit, or test a seasonal food claim, the system SHALL retain the originating observations and outcomes per living colony, count each observation once across relays, and remove the claim when its last holder is removed.
- REQ-032 (Consequential colony choices): WHEN a colony selects an available resource strategy, the system SHALL apply the strategy's defined resource cost and record its resulting outcome.
- REQ-033 (Traceable colony history): WHEN a keeper inspects a recorded choice, the system SHALL show its recorded context, action, and linked observed outcome, identifying unavailable outcomes without inventing motives.
- REQ-034 (MAW working memory): WHERE MAW working memory is enabled, the system SHALL hold each living maw's last sustained cue (hostiles near the maw, or food gain) across cue-free ticks and bias that maw's labor assignment by it at planner ticks, ignoring a single opposing pulse; while the hostile cue is held, unladen workers farther than 8 cells SHALL walk back toward the maw.
- REQ-037 (Spawn working memory): WHERE spawn working memory is enabled, each worker SHALL hold its own last sustained cue (enemy near it, or food grabbed on its previous tick) and, while unladen with the enemy cue held, walk back toward its maw.
- REQ-035 (MAW motif transfer): WHERE motif transfer is enabled, WHEN a gift is delivered, the recipient maw SHALL, with probability equal to its plasticity, blend its labor bias halfway toward the sender's.
- REQ-036 (Mutation polarity): WHERE mutation polarity is enabled, WHEN a colony is refounded, the system SHALL lower the mutation rate if the fallen colony outlived every earlier one, and otherwise raise it with each consecutive non-improvement, within 0.05 to 0.40.

Acceptance for REQ-031–033: under the opt-in gate, observe real sowing and crop outcomes; relay evidence by unique trial identity only on gift acceptance; bound storage and remove retired holders; compare eligible food tribute cost and expected trust benefit without random draws; record the actual debit, directional trust change and outcome exactly once; display pending as unavailable; preserve old-save operation and gate-off baseline. Detailed formulas and lifecycle rules are in `.tmp/plan.md` TheCity follow-on. Verification remains OPEN.

## Non-Functional Requirements
- NFR-001: Runs must avoid crashes and NaN directives (objective.md Q2).
- NFR-002: The regression battery must pass with gates off (objective.md Q1).
- NFR-003: Small simulations must fit the fast-iteration budget (objective.md Q3).
- NFR-004: Learning and gameplay outcomes must be measured separately (objective.md).
- NFR-005: Optional changes must support reproducible baseline comparison.

## Constraints
- C-001: Preserve GA evolution (objective.md Q4).
- C-002: Follow the layout contract in `docs/specs/SPEC_LAYOUT.md`.
- C-003: Preserve byte-identical behavior when applicable feature gates are off.
- C-004: Treat design-only or deferred features as unverified until tested.

## User Stories
### US-001
- Role: keeper; Goal: watch a living terrarium; Benefit: observe ecology.
- Acceptance: demonstrate the linked requirements on representative inputs; Links: REQ-001, REQ-002, REQ-003.
### US-002
- Role: keeper; Goal: intervene with hands; Benefit: influence colonies.
- Acceptance: demonstrate the linked requirements on representative inputs; Links: REQ-005, REQ-006.
### US-003
- Role: colony; Goal: escape the glass; Benefit: advance intelligence.
- Acceptance: demonstrate the linked requirements on representative inputs; Links: REQ-007, REQ-008.
### US-004
- Role: researcher; Goal: evolve and train brains; Benefit: study adaptive behavior.
- Acceptance: demonstrate the linked requirements on representative inputs; Links: REQ-009, REQ-010, REQ-011, REQ-012.
### US-005
- Role: researcher; Goal: measure survival; Benefit: assess fitness.
- Acceptance: demonstrate the linked requirements on representative inputs; Links: REQ-013.
### US-006
- Role: colony; Goal: exchange labor and goods; Benefit: obtain resources.
- Acceptance: demonstrate the linked requirements on representative inputs; Links: REQ-014, REQ-015, REQ-017.
### US-007
- Role: colony; Goal: choose between force and wages; Benefit: pursue advantage.
- Acceptance: demonstrate the linked requirements on representative inputs; Links: REQ-016, REQ-018.
### US-008
- Role: observer; Goal: follow houses and politics; Benefit: understand history.
- Acceptance: demonstrate the linked requirements on representative inputs; Links: REQ-019, REQ-020, REQ-021, REQ-022.
### US-009
- Role: keeper; Goal: communicate with colonies; Benefit: share ideas.
- Acceptance: demonstrate the linked requirements on representative inputs; Links: REQ-024, REQ-025, REQ-026.
### US-010
- Role: developer; Goal: inspect views and compare disabled gates; Benefit: protect usability and compatibility.
- Acceptance: demonstrate the linked requirements on representative inputs; Links: REQ-023, REQ-027, REQ-028, REQ-029, REQ-030.
