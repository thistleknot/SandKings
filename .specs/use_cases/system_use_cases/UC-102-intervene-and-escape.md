# Use Case: Intervene and Escape

## Overview

**Use Case ID:** UC-102
**Use Case Name:** Intervene and Escape
**Primary Actor:** Keeper
**Goal:** Affect colonies and follow their escape.
**Trigger:** Keeper selects an intervention.
**Status:** Draft
**Requirements:** [REQ-005, REQ-006, REQ-007, REQ-008](../../reqs/requirements.md)

## Preconditions

- The relevant simulation or comparison environment is available.

## Main Success Scenario

1. Keeper selects a hand or gift.
2. System applies the selected intervention.
3. System updates awareness when a colony breaches the glass.
4. Keeper shows escape and subsequent progression when conditions permit.

## Alternative Flows

### A1: Alternate condition

**Trigger:** The door is opened (step 3)
**Flow:**

1. System enables eligible escape.
2. Use case continues at step 4.

### A2: Unable to complete

**Trigger:** The requested operation cannot be completed (step 2)
**Flow:**

1. System reports the failure or leaves the outcome unavailable.
2. Use case ends.

## Postconditions

### Success Postconditions

- The world records the resulting intervention and progression.

### Failure Postconditions

- The requested outcome is not represented as successfully completed.

## Business Rules

### BR-001: Governing behavior

A successful breach or keeper-opened door enables escape.

## Traceability and recovery status

Brownfield recovery 2026-12-21; draft intent, not evidence of implementation or acceptance. See [entity model](../../model/entity_model/entity_model.md) and [file ontology](../../model/file_ontology.md).
