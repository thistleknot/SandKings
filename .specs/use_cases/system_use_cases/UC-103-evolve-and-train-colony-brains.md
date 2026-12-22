# Use Case: Evolve and Train Colony Brains

## Overview

**Use Case ID:** UC-103
**Use Case Name:** Evolve and Train Colony Brains
**Primary Actor:** Researcher
**Goal:** Obtain adaptive policies and fitness evidence.
**Trigger:** Researcher starts a training cycle.
**Status:** Draft
**Requirements:** [REQ-009, REQ-010, REQ-011, REQ-012, REQ-013](../../reqs/requirements.md)

## Preconditions

- The relevant simulation or comparison environment is available.

## Main Success Scenario

1. Researcher configures a training cycle.
2. System selects and mutates a lineage.
3. System trains maw and spawn policies and applies enabled topology or capacity evolution.
4. Researcher presents fitness and lineage evidence.

## Alternative Flows

### A1: Alternate condition

**Trigger:** Topology evolution is disabled (step 3)
**Flow:**

1. System retains the baseline readout connectivity.
2. Use case continues at step 4.

### A2: Unable to complete

**Trigger:** The requested operation cannot be completed (step 2)
**Flow:**

1. System reports the failure or leaves the outcome unavailable.
2. Use case ends.

## Postconditions

### Success Postconditions

- The cycle provides fitness and lineage evidence.

### Failure Postconditions

- The requested outcome is not represented as successfully completed.

## Business Rules

### BR-001: Governing behavior

The intended maw-to-spawn learning allocation is 85:15; validation is required.

## Traceability and recovery status

Brownfield recovery 2026-12-21; draft intent, not evidence of implementation or acceptance. See [entity model](../../model/entity_model/entity_model.md) and [file ontology](../../model/file_ontology.md).
