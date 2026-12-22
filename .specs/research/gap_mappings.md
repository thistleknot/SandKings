# Research gap mappings

Recovered 2026-12-21; conceptual mappings, not claims of paper replication.

## TheCity review of existing specifications — 2026-12-21

Source: [TheCity project description](https://www.reddit.com/r/LocalLLM/comments/1yqhkpm/i_built_a_medieval_village_where_130_ai_agents/), supplied by the user. The following compare written contracts, not independently verified runtime behavior.

- **OPEN — Evidence versus extraction (`REQ-026`, `SPEC_FOL_TONGUE`, UC-105):** The FOL spec labels confidence 1.0 extracted from text as `[observed]`; this establishes a direct extraction from a sentence, not a colony's observation of a world event. Its acceptance checks exercise extraction and formatting, but do not distinguish a false written claim from a directly witnessed event. T5 should examine the actual tag and action paths and reconcile this semantic distinction before a knowledge mechanic relies on them.
- **OPEN — Choice under pressure (`REQ-019`, `SPEC_POLITICS` P6/P11, `SPEC_SCARCITY_WAR` SW1):** Existing rules already encode costly gifts, cooperation and betrayal, but P6 requires food above the war chest and SW1 protects truces while hungry. A starving ally breaking a truce for food is therefore excluded by the written rules. Preserve that contract unless deliberately revised; assess whether permitted choices still create meaningful tradeoffs by comparing outcomes in matched states. Do not describe that excluded scenario as existing behavior.
- **OPEN — Knowledge versus lessons (`REQ-024`, `SPEC_CODEX` CX2–CX4):** The codex uses a curated, cooperation-biased corpus and applies lesson nudges. This is a different mechanism from testing competing claims about a world. A potential extension should first compare existing FOL and codex paths and measure independent observations, propagation, erroneous claims, and loss of the last holder; repeated relays of one observation must not count as independent confirmation. Reconcile `SPEC_TONGUE`'s objection to an explicit belief state before choosing a representation.
- **OPEN — History as evidence (`REQ-020`, `SPEC_DYNASTIES` D4/D12, UC-105):** The dynasty spec records house-attributed events and tests readable sagas, but its acceptance does not establish that an observer can connect a choice's available context, action and later consequence. Review existing chronicle records before adding fields; distinguish recorded events from inferred motives and preserve pruning and succession attribution.
- **OPEN — Gate contract (`REQ-030`, `SPEC_SCARCITY_WAR`):** Its status calls scarcity war non-optional while its body specifies a disabled gate and byte-identical baseline. Determine actual entrypoint and flag behavior before treating either statement as authoritative; retain the existing T8 baseline verification.

- DRQ: sparse encoded state and evolved readout inform the Sand Kings brain; transfer to terrarium outcomes remains an empirical gap (`docs/specs/SPEC_INDEX.md`, `progress.md`).
- Bitter Lesson: prefer scalable learning and selection to authored behavioral composites; causal gains require matched outcome measurements (`SPEC_FEATURES.md` and `SPEC_LONGEVITY_FITNESS.md` as indexed).
- Capsim / Ricardo: comparative advantage and scarce factors motivate labor, wage and force exchange; equilibrium and gameplay outcomes need validation (`docs/decisions/2026-07-09-intercolony-relations-spectrum.md`).
- Baldwin effect: inherited instinct and within-life learning motivate warm-started policies; inheritance of learned changes is not established (`progress.md`, `objective.md`).
- RLOO / TD(lambda): relative baselines and eligibility traces address credit assignment; the reported RL runs do not establish the unbuilt L2/L3 survival learner (`progress.md`, `goals.md`).
