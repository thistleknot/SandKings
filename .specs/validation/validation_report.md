# Validation report

Brownfield recovery 2026-12-21; human acceptance and application behavior remain OPEN.

| Phase | Source IDs | Objective | Verifiable inputs | Expected output / format | Observed output | Evidence | Bug / disposition |
|---|---|---|---|---|---|---|
| Specification | UC-001–005, UC-101–106 | Strict structural validity | 11 current UC Markdown files | zero errors and warnings | 11 files, 0 errors, 0 warnings | strict validator command below | CLOSED for format only |
| Model | REQ-029, DEC-005 | Load recovered model | sandkings.ecore and generated package | EPackage sandkings and importable Python package | Ecore: sandkings generated: sandkings | loader command below | CLOSED for load/import only |
| Traceability | REQ-001–030, US-001–010 | establish full chain | requirements, use cases, ontology, tests | explicit steps and symbols linked to test evidence | incomplete links marked OPEN | traceability matrix | OPEN: semantic trace and test execution |
| Implementation | REQ-013, REQ-011, REQ-026 | survival and optional brain features | representative seeded runs | required outcomes and reproducible artifacts | not executed | tasks T1–T5 | OPEN: implementation and acceptance |
| Acceptance | REQ-001–030 | user-valued workflows | deployed build and human test cases | accepted outcomes and recorded feedback | not performed | none | OPEN: UAT |
| TheCity automated | REQ-031–033, UC-104, UC-105 | claim lifecycle, reserve-versus-reputation tribute choice, linked history | `tests/test_knowledge.py`, `test_politics.py`, `test_dynasties.py`, `test_population.py`, `test_fol_tongue.py`, `test_tongue.py` | all pass | 103 passed (119.32 s), before the runner-registration test was added | pytest commands below | CLOSED for the named suites; human acceptance OPEN |
| TheCity matched comparison | REQ-030–033 | enabled versus gate-off outcomes, seeds 71/72/73 | seeded 48x36x12, 3 colonies, harsh, 600 steps each | no crash or NaN; bounded stores; gate-off deterministic | see TheCity measurements | `tests/test_knowledge.py` acceptance tests | OPEN limits listed below |

## Executed checks

- `C:\Users\user\py310\Scripts\python.exe C:\Users\user\.skills\use-case-spec\scripts\validate_use_case.py --strict <all 11 UC-*.md files>`: exit 0, 0 errors, 0 warnings.
- `C:\Users\user\py310\Scripts\python.exe -c "import sys; from pyecore.resources import ResourceSet, URI; r=ResourceSet().get_resource(URI('.specs/model/ecore/sandkings.ecore')); sys.path.insert(0,'.specs/model/generated'); import sandkings; print('Ecore:',r.contents[0].name,'generated:',sandkings.__name__)"`: exit 0.
- Manifest integrity command is run after this report is written; see current session output. It verifies hashes and ordering, not semantic completeness.

## TheCity measurements, 2026-12-21

Command: `python -m pytest tests/test_knowledge.py -q -k matched_three_seed` with `ACCEPT_STEPS` set to 600, then to 1400 for seed 71 only (defaults restored to 150). Output of the 600-step run (gate off | gate on):

```
seed 71: food 4108.6 | 3762.1; units 88 | 90; alive 3 | 3; ms/step 52.2 | 66.7; trials 109 {'ripe': 72, 'frost': 0, 'destroyed': 9, None: 28}; decisions {'send': 0, 'decline': 3}
seed 72: food 1388.1 | 1536.2; units 90 | 90; alive 3 | 3; ms/step 62.5 | 67.2; trials 104 {'ripe': 62, 'frost': 0, 'destroyed': 6, None: 36}; decisions {'send': 0, 'decline': 2}
seed 73: food 1618.2 | 1618.2; units 90 | 90; alive 3 | 3; ms/step 70.8 | 72.1; trials 139 {'ripe': 45, 'frost': 0, 'destroyed': 26, None: 68}; decisions {'send': 0, 'decline': 0}
```

1400 steps, seed 71: food 2618.8 | 3996.5; units 35 | 55; ms/step 39.0 | 45.3; trials 87 (ripe 74, destroyed 9, pending 4); decisions send 0, decline 9.

- Seed 73 is identical on and off (1618.2 | 1618.2) and recorded 0 decisions; seeds 71 and 72 differ and recorded declines (3 and 2). That is the discriminating pattern for the choice rule: where it declined a tribute the legacy rule would have sent, the trajectory diverged; where it was never consulted, nothing moved. It does not show the divergence is an improvement; food and units go both ways.
- Gate off, same seed twice: identical state, RNG stream and voxels, and no `_colony_knowledge` or `_colony_decisions` attribute exists (`test_acceptance_gate_off_is_deterministic_and_allocates_nothing`).
- Pickle round-trip then 20 further steps succeeded for all three enabled sims.
- Cost: +1 to +14 ms per step enabled, roughly 2 to 28 percent, from one timing per arm; no repeats, so the spread is not measured.

## Current result after the choice-rule revision (supersedes the measurements and the first three limits above/below)

Benefit now divides the expected trust gain by `GIFT_TRUST_FOOD` (was 100, which declined every natural choice).

- 600 steps, gate on, seeds 71/72/73: decisions send 3/3/0, decline 0/0/0; accepted 0/2/0, pending 3/1/0; food identical to gate off on all three seeds.
- Claims relayed between colonies (trial ids held by more than one holder): 0/14/0.
- Gate off versus pre-change `HEAD` `sim/` (300 steps, seeds 71/72/73): identical digests (`fccce5ac8b6af8b6`, `278da9bbb649b971`, `d3c92eec36b8a84c`), via `.tmp/gate_off_digest.py`.
- `python run_tests.py` for knowledge, politics, dynasties, population and tongue: 0 failed.
- Still not shown in a natural run: a declined, refused or lost tribute, a frost outcome, and any outcome improvement. Human acceptance not performed.

## TheCity limits (NOT TESTED or not shown)

- Gate-off identity against the PRE-CHANGE code is NOT TESTED. Every `git` command was refused for approval this session, so no pre-change checkout could be exported. What is shown is gate-off determinism and the absence of lazy state; the early-return guards in each hook were read, not diffed against a baseline.
- `python run_tests.py <suites>` was NOT RUN (refused for approval). Substitute: the same suites under pytest, plus a test that `run_tests._reset_gates` restores the new gate.
- `tools/measure_objective.py` was not run.
- Natural runs produced 0 dispatched tributes in all 4 seeded runs (14 declines in total) and 0 frost outcomes (a frost needs a non-oasis crop still unripe at Chill; none was), so accepted, refused, lost and frost are exercised only by constructed cases, not by a natural run. Whether the choice rule ever sends at typical loyalties in a long run is unmeasured.
- Human acceptance (UC-104, UC-105) is not performed.

## Full `tests/` sweep under raw pytest, 2026-12-21

`python -m pytest tests -q -p no:cacheprovider`: first run `909 passed, 3 failed in 721.07s`; second run, after hardening my determinism test with the battery's own `_reset_gates` and `_seed`, `910 passed, 2 failed in 528.67s`.

- `tests/test_effects.py::test_gate_default_off` FAILS in the sweep. Cause shown: `python -m pytest tests/test_chemical_war.py tests/test_effects.py -k "chemical_war or gate_default_off"` -> `8 passed, 1 failed`; `tests/test_chemical_war.py:75` sets `EFFECTS_ENABLED = True` and never restores it. `run_tests.py` resets gates between suites; raw pytest does not. Not caused by this work; left unfixed (outside scope).
- `tests/test_dashboard.py::test_frame_png_renders_without_pygame` FAILS in the sweep and PASSES alone (`16 passed`). `pygame` is already in `sys.modules` from an earlier test module; which one was not identified. This work adds no module-level pygame import (`live_view` is imported inside test functions only); not bisected.
- First-run failure of `test_acceptance_gate_off_is_deterministic_and_allocates_nothing` (sweep only): two same-seed gate-off runs differed once other suites had run. Cause not identified; the test now starts each run from `run_tests._reset_gates()` and `_seed()` and passed in the second sweep. This shows the test was sensitive to leaked cross-suite state, not that the leaked state was found.

## Limitations

The diagrams have not been independently visually inspected in this stage; actual generator execution, application behavior, GUI/executable checks, consumer boundary and human acceptance remain unverified. The generated model is structure, not behavior; handwritten runtime ownership requires confirmation. No claim of outcome improvement is supported.

## TheCity natural outcomes at 1400 steps, 2026-12-21 (seeds 71/72/73)

Accepted 12, lost 9, refused 1, declined 5, pending 1: every outcome occurs in natural runs (`.tmp/compare_runs.py`). Frost still not observed.

Frost, 2026-12-21 (`.tmp/frost_probe.py`, seeds 71/72/73): no crop and no pending trial is alive at step 1199, so Chill has nothing to kill. Every trial closed as ripe or destroyed. Why sowing has stopped or emptied by then was not investigated.
Cause (2026-12-21): by design (T20). `_sow_window_open` allows non-oasis sowing only while the crop (CROP_GROWDUR 300) can ripen before Dust at step 800, so young non-oasis crops do not reach Chill. Natural frost is not expected; constructed tests remain the coverage.
