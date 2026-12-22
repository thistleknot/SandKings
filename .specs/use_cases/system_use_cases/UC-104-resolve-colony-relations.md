# Use Case: Resolve Colony Relations

## Overview

**Use Case ID:** UC-104
**Use Case Name:** Resolve Colony Relations
**Primary Actor:** Colony
**Goal:** Pursue resources through exchange or conflict.
**Trigger:** Colony encounters another colony.
**Status:** Draft
**Requirements:** [REQ-014, REQ-015, REQ-016, REQ-017, REQ-018, REQ-019, REQ-032, REQ-033](../../reqs/requirements.md)

## Preconditions

- The relevant simulation or comparison environment is available.

## Main Success Scenario

1. Colony encounters another colony.
2. System evaluates wage, force and annihilation options when available.
3. System settles the chosen interaction and updates value and trust.
4. Colony observes resulting resources and relations.

## Alternative Flows

### A1: Alternate condition

**Trigger:** A laborer defies coercion (step 3)
**Flow:**

1. System resolves the defiance according to applicable rules.
2. Use case continues at step 4.

### A2: Unable to complete

**Trigger:** The requested operation cannot be completed (step 2)
**Flow:**

1. System reports the failure or leaves the outcome unavailable.
2. Use case ends.

## Postconditions

### Success Postconditions

- Resources and relations reflect the resolved interaction.

### Failure Postconditions

- The requested outcome is not represented as successfully completed.

## Business Rules

### BR-001: Governing behavior

A relation tracks directional trust and may include truces or betrayal.

## Traceability and recovery status

### Planned choice evidence (REQ-032–033; OPEN)

When the optional feature is enabled and a food gift satisfies the existing eligibility checks, compare the reserve cost, (1 - loyalty) * clamp(amount / food), against the relationship benefit, loyalty * clamp(expected trust gain / GIFT_TRUST_FOOD). Decline without debiting resources when benefit does not exceed cost. On dispatch, record sender and recipient founding identities, house labels, step, food, loyalty, trust, action and the actual escrow debit. Link the subsequent accepted, refused or lost outcome to that record exactly once, including actual quantity and directional trust change when available. Show pending when no outcome is known. Retain at most 800 records in oldest-first eviction order. Gold gifts retain their existing rules. The feature defaults off and consumes no extra random draws. Sources: REQ-032–033 and .tmp/plan.md, TheCity follow-on.

Brownfield recovery 2026-12-21; draft intent, not evidence of implementation or acceptance. See [entity model](../../model/entity_model/entity_model.md) and [file ontology](../../model/file_ontology.md).
