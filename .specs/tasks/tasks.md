# Implementation and remediation stories

Brownfield recovery 2026-12-21. All stories OPEN; file paths are investigation candidates, not approved edit scopes. Implementation is outside this recovery stage.

## T1 — L2 survival fitness [OPEN]

Authority: REQ-013, DEC-004. Candidate files: `sim/evolution.py`, `tests/test_evolution.py`. Acceptance: compare matched survival outcomes and fitness for three varied lineages. Verify: `C:\Users\user\py310\Scripts\python.exe -m pytest tests/test_evolution.py -q` plus a targeted new regression demonstrating the stated acceptance; existing tests alone are not evidence of closure.

## T2 — L3 lineage fitness [OPEN]

Authority: REQ-013, DEC-002. Candidate files: `sim/evolution.py`, `tests/test_evolution.py`. Acceptance: verify lineage fitness over successive generations with a negative control. Verify: `C:\Users\user\py310\Scripts\python.exe -m pytest tests/test_evolution.py -q` plus a targeted new regression demonstrating the stated acceptance; existing tests alone are not evidence of closure.

## T3 — H1 hive attention [OPEN]

Authority: REQ-010, DEC-003. Candidate files: `sim/neural_hive.py`, `tests/test_hive_monitor.py`. Acceptance: verify attention changes directives when enabled and baseline remains identical when disabled. Verify: `C:\Users\user\py310\Scripts\python.exe -m pytest tests/test_hive_monitor.py -q` plus a targeted new regression demonstrating the stated acceptance; existing tests alone are not evidence of closure.

## T4 — NEAT status reconciliation [OPEN]

Authority: REQ-011, DEC-004. Candidate files: `sim/neat.py`, `tests/test_neat.py`. Acceptance: reconcile enabled flags and topology mutation behavior with tests and recovered intent. Verify: `C:\Users\user\py310\Scripts\python.exe -m pytest tests/test_neat.py -q` plus a targeted new regression demonstrating the stated acceptance; existing tests alone are not evidence of closure.

## T5 — FOL status reconciliation [OPEN]

Authority: REQ-026, DEC-004. Candidate files: `sim/tongue.py`, `tests/test_fol_tongue.py`. Acceptance: verify proposition and qualifier flow and reconcile implemented versus planned status. Verify: `C:\Users\user\py310\Scripts\python.exe -m pytest tests/test_fol_tongue.py -q` plus a targeted new regression demonstrating the stated acceptance; existing tests alone are not evidence of closure.

## T6 — Slot scrub wiring [OPEN]

Authority: REQ-004, DEC-002. Candidate files: `sim/terrarium.py`, `tests/test_population.py`. Acceptance: verify reused slots clear prior colony state across three respawns. Verify: `C:\Users\user\py310\Scripts\python.exe -m pytest tests/test_population.py -q` plus a targeted new regression demonstrating the stated acceptance; existing tests alone are not evidence of closure.

## T7 — Generated-class consumption boundary [OPEN]

Authority: REQ-029, DEC-005. Candidate files: `.specs/model/generated/sandkings/sandkings.py`, `tests/test_spec_index.py`. Acceptance: establish actual consumers and decide integration or explicitly documented model-only role; protect handwritten behavior. Verify: `C:\Users\user\py310\Scripts\python.exe -m pytest tests/test_spec_index.py -q` plus a targeted new regression demonstrating the stated acceptance; existing tests alone are not evidence of closure.

## TheCity follow-on, 2026-12-21 (REQ-031–033; gate `COLONY_KNOWLEDGE_ENABLED`)

Execution contract and evidence: `.tmp/plan.md` Layers 15–18. TC-1 spec settlement [DONE]; crop trials and bounded claims (TC-2) [DONE]; gift relay and CLI/runner gate (TC-5) [DONE]; reserve-versus-reputation choice (TC-3) [DONE]; linked decision records (TC-6) [DONE]; saga screen and export (TC-7) [DONE]; integration and acceptance (TC-4) [BLOCKED] on two checks that need approval this session could not obtain: named `run_tests.py` suites and the gate-off comparison against a pre-change checkout. Human acceptance remains OPEN.

## T8 — Disabled-feature regression [OPEN]

Authority: REQ-030, DEC-006. Candidate files: `sim/terrarium.py`, `tests/test_experiment_procedure.py`. Acceptance: compare seeded gate-off outputs byte-for-byte against baseline. Verify: `C:\Users\user\py310\Scripts\python.exe -m pytest tests/test_experiment_procedure.py -q` plus a targeted new regression demonstrating the stated acceptance; existing tests alone are not evidence of closure.

