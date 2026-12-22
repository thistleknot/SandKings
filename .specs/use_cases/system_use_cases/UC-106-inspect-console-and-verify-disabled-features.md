# Use Case: Inspect Console and Verify Disabled Features

## Overview

**Use Case ID:** UC-106
**Use Case Name:** Inspect Console and Verify Disabled Features
**Primary Actor:** Developer
**Goal:** Inspect a run and verify baseline preservation.
**Trigger:** Developer opens a view or requests a baseline comparison.
**Status:** Draft
**Requirements:** [REQ-027, REQ-028, REQ-029, REQ-030](../../reqs/requirements.md)

## Preconditions

- The relevant simulation or comparison environment is available.

## Main Success Scenario

1. Developer opens the console and viewer.
2. System presents world state and telemetry.
3. System runs a comparison with the applicable feature disabled.
4. Developer inspects the output and comparison result.

## Alternative Flows

### A1: Alternate condition

**Trigger:** The comparison differs (step 3)
**Flow:**

1. System reports the mismatch for investigation.
2. Use case continues at step 4.

### A2: Unable to complete

**Trigger:** The requested operation cannot be completed (step 2)
**Flow:**

1. System reports the failure or leaves the outcome unavailable.
2. Use case ends.

## Postconditions

### Success Postconditions

- The developer has a visible comparison result.

### Failure Postconditions

- The requested outcome is not represented as successfully completed.

## Business Rules

### BR-001: Governing behavior

The disabled feature output must match the baseline byte for byte.

## Traceability and recovery status

Brownfield recovery 2026-12-21; draft intent, not evidence of implementation or acceptance. See [entity model](../../model/entity_model/entity_model.md) and [file ontology](../../model/file_ontology.md).
