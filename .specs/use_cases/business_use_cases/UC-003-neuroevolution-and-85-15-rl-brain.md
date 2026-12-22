# Use Case: Neuroevolution and 85 15 RL Brain

## Overview

**Use Case ID:** UC-003
**Use Case Name:** Neuroevolution and 85 15 RL Brain
**Primary Actor:** Researcher
**Goal:** Study adaptive colony intelligence.
**Trigger:** Researcher starts an evolution and learning run.
**Status:** Draft
**Requirements:** [REQ-009, REQ-010, REQ-011, REQ-012, REQ-013](../../reqs/requirements.md)

## Preconditions

- The relevant simulation or comparison environment is available.

## Main Success Scenario

1. Researcher configures evolution and learning.
2. System selects and mutates lineages.
3. System learns policy weights and, when enabled, evolves connectivity and capacity.
4. Researcher examines survival and lineage evidence.

## Alternative Flows

### A1: Alternate condition

**Trigger:** An optional neural feature is disabled (step 3)
**Flow:**

1. System uses the applicable baseline behavior.
2. Use case continues at step 4.

### A2: Unable to complete

**Trigger:** The requested operation cannot be completed (step 2)
**Flow:**

1. System reports the failure or leaves the outcome unavailable.
2. Use case ends.

## Postconditions

### Success Postconditions

- The researcher can inspect lineage and learning evidence.

### Failure Postconditions

- The requested outcome is not represented as successfully completed.

## Business Rules

### BR-001: Governing behavior

The intended learning allocation is 85 percent maw and 15 percent spawn; actual allocation requires verification.

## Traceability and recovery status

Brownfield recovery 2026-12-21; draft intent, not evidence of implementation or acceptance. See [entity model](../../model/entity_model/entity_model.md) and [file ontology](../../model/file_ontology.md).
