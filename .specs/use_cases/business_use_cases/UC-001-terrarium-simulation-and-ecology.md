# Use Case: Terrarium Simulation and Ecology

## Overview

**Use Case ID:** UC-001
**Use Case Name:** Terrarium Simulation and Ecology
**Primary Actor:** Keeper
**Goal:** Observe a living terrarium.
**Trigger:** Keeper starts a simulation.
**Status:** Draft
**Requirements:** [REQ-001, REQ-002, REQ-003, REQ-004](../../reqs/requirements.md)

## Preconditions

- The relevant simulation or comparison environment is available.

## Main Success Scenario

1. Keeper starts the terrarium.
2. System establishes terrain and colonies.
3. System advances foraging, feeding and encounters.
4. Keeper observes ecological changes.

## Alternative Flows

### A1: Alternate condition

**Trigger:** A colony falls (step 3)
**Flow:**

1. System refills the available colony slot when supported.
2. Use case continues at step 4.

### A2: Unable to complete

**Trigger:** The requested operation cannot be completed (step 2)
**Flow:**

1. System reports the failure or leaves the outcome unavailable.
2. Use case ends.

## Postconditions

### Success Postconditions

- The observed world advances.

### Failure Postconditions

- The requested outcome is not represented as successfully completed.

## Business Rules

### BR-001: Governing behavior

Foraging, combat and refill are governed by the recovered requirements.

## Traceability and recovery status

Brownfield recovery 2026-12-21; draft intent, not evidence of implementation or acceptance. See [entity model](../../model/entity_model/entity_model.md) and [file ontology](../../model/file_ontology.md).
