# Use Case: Adapt MAW Behaviour

## Overview

**Use Case ID:** UC-107
**Use Case Name:** Adapt MAW Behaviour
**Primary Actor:** Keeper
**Goal:** Let maws keep a recent cue, learn labor habits from allies and escape stagnation.
**Trigger:** Keeper runs the simulation with one of the three optional features enabled.
**Status:** Draft
**Requirements:** [REQ-034, REQ-035, REQ-036, REQ-037](../../reqs/requirements.md)

## Preconditions

- The MAW cognitive brain is enabled for working memory and motif transfer.

## Main Success Scenario

1. Keeper runs the simulation with the features enabled.
2. System steps each living maw's working memory every tick with the cue observed at that tick.
3. System biases that maw's labor assignment by the held cue at each planner tick.
4. System blends a recipient maw's labor bias toward the sender's after a delivered gift.
5. System sets the mutation rate from the fallen colony's lifespan at each refounding.

## Alternative Flows

### A1: No cue held

**Trigger:** The memory abstains (step 3)
**Flow:**

1. System assigns labor without a cue bias.
2. Use case continues at step 4.

### A2: Comprehension fails

**Trigger:** The recipient's plasticity draw fails (step 4)
**Flow:**

1. System leaves the recipient's labor bias unchanged.
2. Use case continues at step 5.

## Postconditions

### Success Postconditions

- Each enabled feature has changed only the state named in its step.

### Failure Postconditions

- With a feature disabled, no state is allocated and no random number is drawn.

## Business Rules

### BR-001: Cue rule

Cue A is a living enemy unit within 5 cells of the maw; cue B is a rise in stored food; A wins when both hold. A adds 0.5 to combat labor bias and B adds 0.5 to foraging, for that planner tick only. While A is held, each unladen worker farther than 8 cells from its maw steps toward it instead of doing its labor.

### BR-003: Spawn memory

With spawn memory enabled, a worker uses its own memory in place of the maw's: cue A is a living enemy unit within 5 cells of the worker, cue B is food grabbed on its previous tick, the memory steps once every tick, and the recall rule of BR-001 applies.

### BR-002: Polarity rule

Improvement gives 0.7 times the base rate; the n-th consecutive non-improvement gives base times (1 + 0.25 min(n, 4)); the result is clamped to 0.05 through 0.40.
