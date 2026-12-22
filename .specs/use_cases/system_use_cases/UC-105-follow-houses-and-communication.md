# Use Case: Follow Houses and Communication

## Overview

**Use Case ID:** UC-105
**Use Case Name:** Follow Houses and Communication
**Primary Actor:** Keeper
**Goal:** Follow house succession and communicate with colonies.
**Trigger:** Keeper requests house history or addresses a colony.
**Status:** Draft
**Requirements:** [REQ-020, REQ-021, REQ-022, REQ-023, REQ-024, REQ-025, REQ-026, REQ-031, REQ-033](../../reqs/requirements.md)

## Preconditions

- The relevant simulation or comparison environment is available.

## Main Success Scenario

1. Keeper requests history or addresses a colony.
2. System presents house identity and available history.
3. System processes eligible lessons, language or structured propositions.
4. Keeper observes the response and succession state.

## Alternative Flows

### A1: Alternate condition

**Trigger:** A house has become extinct (step 3)
**Flow:**

1. System shows available history and permits slot refill.
2. Use case continues at step 4.

### A2: Unable to complete

**Trigger:** The requested operation cannot be completed (step 2)
**Flow:**

1. System reports the failure or leaves the outcome unavailable.
2. Use case ends.

## Postconditions

### Success Postconditions

- The requested history or communication result is available.

### Failure Postconditions

- The requested outcome is not represented as successfully completed.

## Business Rules

### BR-001: Governing behavior

Structured propositions contain subject, predicate and object with applicable qualifiers.

### BR-002: Corpus provenance

For a text-derived proposition, identify a direct or derived text extraction without claiming that it was observed in the simulated world; extraction confidence alone does not establish truth. Source: `docs/specs/SPEC_FOL_TONGUE.md`, current clarification 2026-12-21.

## Traceability and recovery status

### Planned knowledge and history (REQ-031, REQ-033; OPEN)

When enabled, a successful sowing creates a trial recording planting season, oasis status, actual seed cost and a unique observation identity. Record ripe, frost or destruction only when the corresponding crop transition is observed. Successful delivery of a physical gift shares the sender's newest claim and original evidence identities; refusal or loss shares nothing. Merge by observation identity, retain at most 16 claims per holder and 32 evidence records per claim, and evict oldest first. Remove a holder's records on death or slot reuse while preserving copies held by living colonies. Old saves start with empty state. The keeper's saga shows the recorded choice context, action, debit and observed outcome or pending status. Sources: REQ-031 and REQ-033, .tmp/plan.md, TheCity follow-on.

Brownfield recovery 2026-12-21; draft intent, not evidence of implementation or acceptance. See [entity model](../../model/entity_model/entity_model.md) and [file ontology](../../model/file_ontology.md).
