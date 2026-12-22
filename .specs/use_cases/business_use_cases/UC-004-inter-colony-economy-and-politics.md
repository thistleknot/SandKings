# Use Case: Inter Colony Economy and Politics

## Overview

**Use Case ID:** UC-004
**Use Case Name:** Inter Colony Economy and Politics
**Primary Actor:** Observer
**Goal:** Follow exchange, power and house history.
**Trigger:** Observer observes colonies interacting.
**Status:** Draft
**Requirements:** [REQ-014, REQ-015, REQ-016, REQ-017, REQ-018, REQ-019, REQ-020, REQ-021, REQ-022, REQ-023, REQ-032, REQ-033](../../reqs/requirements.md)

## Preconditions

- The relevant simulation or comparison environment is available.

## Main Success Scenario

1. Observer observes colonies seeking resources.
2. System compares available relation choices and resolves exchange or conflict.
3. System updates labor, trust and house history as applicable.
4. Observer observes succession and population changes.

## Alternative Flows

### A1: Alternate condition

**Trigger:** A house becomes extinct (step 3)
**Flow:**

1. System permits slot refill while retaining applicable history.
2. Use case continues at step 4.

### A2: Unable to complete

**Trigger:** The requested operation cannot be completed (step 2)
**Flow:**

1. System reports the failure or leaves the outcome unavailable.
2. Use case ends.

## Postconditions

### Success Postconditions

- The observer can follow the resulting relations and houses.

### Failure Postconditions

- The requested outcome is not represented as successfully completed.

## Business Rules

### BR-001: Governing behavior

Labor may be compensated or coerced; bargaining compares wages, force and annihilation.

When enabled, a food tribute decision weighs the cost to reserves against its expected relationship benefit and records the actual outcome for the observer (REQ-032–033).

## Traceability and recovery status

Brownfield recovery 2026-12-21; draft intent, not evidence of implementation or acceptance. See [entity model](../../model/entity_model/entity_model.md) and [file ontology](../../model/file_ontology.md).
