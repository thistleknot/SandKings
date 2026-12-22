# Use Case: Keeper Interaction and Breakout Enlightenment

## Overview

**Use Case ID:** UC-002
**Use Case Name:** Keeper Interaction and Breakout Enlightenment
**Primary Actor:** Keeper
**Goal:** Influence colonies and observe escape.
**Trigger:** Keeper intervenes in the terrarium.
**Status:** Draft
**Requirements:** [REQ-005, REQ-006, REQ-007, REQ-008](../../reqs/requirements.md)

## Preconditions

- The relevant simulation or comparison environment is available.

## Main Success Scenario

1. Keeper chooses a hand or gift.
2. System applies the intervention to the world.
3. System shows the colony response and any awareness.
4. Keeper observes an escape and subsequent intelligence progression when its conditions are met.

## Alternative Flows

### A1: Alternate condition

**Trigger:** The keeper opens the door (step 3)
**Flow:**

1. System allows an eligible colony to escape.
2. Use case continues at step 4.

### A2: Unable to complete

**Trigger:** The requested operation cannot be completed (step 2)
**Flow:**

1. System reports the failure or leaves the outcome unavailable.
2. Use case ends.

## Postconditions

### Success Postconditions

- The intervention and any eligible progression are reflected in the world.

### Failure Postconditions

- The requested outcome is not represented as successfully completed.

## Business Rules

### BR-001: Governing behavior

A breach or an opened door enables escape; escape enables post-escape progression.

## Traceability and recovery status

Brownfield recovery 2026-12-21; draft intent, not evidence of implementation or acceptance. See [entity model](../../model/entity_model/entity_model.md) and [file ontology](../../model/file_ontology.md).
