# Use Case: Run Terrarium Ecology

## Overview

**Use Case ID:** UC-101
**Use Case Name:** Run Terrarium Ecology
**Primary Actor:** Keeper
**Goal:** Advance and inspect the ecological world.
**Trigger:** Keeper starts a simulation step.
**Status:** Draft
**Requirements:** [REQ-001, REQ-002, REQ-003, REQ-004, REQ-021, REQ-022](../../reqs/requirements.md)

## Preconditions

- The relevant simulation or comparison environment is available.

## Main Success Scenario

1. Keeper requests advancement.
2. System updates terrain and colony activity.
3. System resolves gathering, feeding and hostile encounters.
4. Keeper shows the updated world and population.

## Alternative Flows

### A1: Alternate condition

**Trigger:** A colony falls (step 3)
**Flow:**

1. System applies eligible slot refill or respawn.
2. Use case continues at step 4.

### A2: Unable to complete

**Trigger:** The requested operation cannot be completed (step 2)
**Flow:**

1. System reports the failure or leaves the outcome unavailable.
2. Use case ends.

## Postconditions

### Success Postconditions

- The world reflects the completed step.

### Failure Postconditions

- The requested outcome is not represented as successfully completed.

## Business Rules

### BR-001: Governing behavior

Refill must remain available even after house extinction.

## Traceability and recovery status

Brownfield recovery 2026-12-21; draft intent, not evidence of implementation or acceptance. See [entity model](../../model/entity_model/entity_model.md) and [file ontology](../../model/file_ontology.md).
