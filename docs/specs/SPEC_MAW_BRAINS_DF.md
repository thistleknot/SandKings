# SPEC: MAW Cognitive Brains, DF Mechanics, Box-Cox Labor Optimizer & Spawn Sub-Networks

Status: SPEC (Layer 1 / T2). Basis: `docs/research/df_53_10_mechanics.md` (T1), `..\brains\spec_simulants.md`, and operator design for MAW (planner) ↔ Spawn (doers).

---

## 1. Feature Gates & Module Layout

- **Gates (default OFF at module import, registered in `run_tests.py._GATE_NAMES`):**
  - `BRAINS_MAW_ENABLED = False`: enables MAW `Brain` planner, `unit_facets`, `labor_optimizer`, terrain-modification job queue, lazy `sim.work_pheromones`, and `SpawnSubnetwork` hooks.
  - `BRAINS_LLM_ENABLED = False`: enables optional local Ollama (`qwen3.5-oc:0.8b`, `embeddinggemma-2:270m`) inside `cognitive_ml.py`; when `False` or unreachable, deterministic offline fallbacks run with zero network calls.
- **Layout (`SPEC_LAYOUT.md` & `C-001`):**
  - `sim/cognitive_brain.py`: stdlib-only port of `..\brains\brain_llm.py` (`C-001` — zero third-party imports).
  - `sim/cognitive_ml.py`: PyTorch + SQLite + Ollama correlates ported from `..\brains\ml_correlates.py` (fail-soft offline).
  - `sim/unit_facets.py`: bounded per-unit DF-inspired facets (`Skills`, `Items`, `Preferences`, `Thoughts`, `Dispositions`).
  - `sim/labor_optimizer.py`: pure-NumPy Box-Cox + normal-distribution Dwarf-Therapist labor optimizer.
  - `sim/spawn_subnetwork.py`: lightweight pheromone-coupled Spawn micro-networks.
  - All modules live directly in `sim/` (no `__init__.py`, flat imports).

---

## 2. DF-Inspired Unit Facets (`sim/unit_facets.py`)

Bounded, minimal basics derived from `docs/research/df_53_10_mechanics.md`:

- **Skills (`UnitSkills`):** Proficiency `xp` in `[0.0, 1.0]` across core labors: `mining`, `masonry`, `operate_pump`, `haul_water`, `farming`, `foraging`, `combat`, `crafting`. Discrete tier `0..5` (`Dabbling`..`Master`). Practice increments XP by `0.02` (capped at `1.0`).
- **Items (`UnitItems`):** Bounded inventory (`max_items = 4`) of basic tools/goods (`pick`, `bucket`, `spear`, `rations`, `tool`) compatible with `tech.py` (`MATERIALS`, `CRAFT_RECIPES`, `CRAFTED_EFFECTS`).
- **Preferences (`UnitPreferences`):** Signed affinity `[-1.0, 1.0]` for `outdoors`, `waterworks`, `mining`, `solitary`, `combat`.
- **Thoughts (`UnitThought`):** Bounded ring buffer (`maxlen = 8`) of `(tag, valence, step)` entries (e.g., `DAMP_WARNING`, `WARM_WARNING`, `WORK_COMPLETED`, `UNDER_PRESSURE`, `WELL_FED`).
- **Dispositions (`UnitDisposition`):** Four normalized traits in `[0.0, 1.0]` (neutral `0.5`): `stress_vulnerability`, `hard_work`, `bravery`, `orderliness`, plus `stress` in `[0.0, 1.0]` (triggers `retreating` / work penalty above `0.85`).

---

## 3. Box-Cox & Normal-Distribution Labor Optimizer (`sim/labor_optimizer.py`)

Pure-NumPy implementation (no `scipy` dependency):

1. **Box-Cox Power Transform (`box_cox_transform(x, lam=None)`):**
   - Shift `x` to strictly positive `x_pos = x - min(x) + 1e-6`.
   - If `lam` is `None`, fit MLE `lam` in `[-2.0, 2.0]` via profile log-likelihood:
     `ll(lam) = -(n / 2) * ln(var(y_lam)) + (lam - 1) * sum(ln(x_pos))`
   - Constant/near-constant columns (`ptp < 1e-9`) return `lam = 1.0` and zeroed standardized values (zero NaN/Inf).
2. **Normal Standardization (`normal_standardize(y)`):**
   - `z = (y - mean(y)) / std(y)` (with `std < 1e-9` -> `0.0`).
3. **Per-MAW Optimization (`MawDesires` & `optimize_labors`):**
   - Each colony's MAW holds its own `MawDesires` (facet weights, labor demand weights, desire goals).
   - Standardized facet matrix `Z` (`N_units x F_facets`) is multiplied by per-MAW labor-facet weight matrix `W` (`F_facets x K_labors`) to yield suitability scores `S` (`N_units x K_labors`), then greedily assigned subject to MAW labor quotas.

---

## 4. MAW Cognitive Brain & Terrain-Modification Planner

- `sim/cognitive_brain.py` provides `Brain` (`SensoryEncoder`, `Amygdala`, `Oscillators`, `Thalamus`, `Workspace`, `Hippocampus`, `PrefrontalCortex`, `BasalGanglia`, `Cerebellum`, `Brainstem`, `FR-S08` world protocol).
- On coarse cadence (`MAW_BRAIN_INTERVAL = 25`), MAW observes colony food, water, threat, and terrain state, steps `Brain`, updates `MawDesires` weights, runs `optimize_labors`, and plans terrain-modification jobs (`dig`, `channel`, `dike`, `bridge`, `reservoir`) respecting DF-inspired `damp` (adjacent water > `0.5`) and `warm` (adjacent fire/hazard) safety gates.

---

## 5. Spawn Pheromone Sub-Networks (`sim/spawn_subnetwork.py`)

- Each unit (`WORKER`, `SCOUT`, `SOLDIER`) queries `SpawnSubnetwork` on its fast tick:
  - Inputs: `3x3x3` local terrain/water summary, 4-channel `PheromoneLayer` gradients + lazy `sim.work_pheromones` beacon gradient, assigned labor one-hot, and `unit_facets` summary.
  - Output: action bias / steering vector + pheromone emission (`emit_task_pheromone`) reinforcing work/food/danger trails.
- **Lazy Pheromone Plane:** `sim.work_pheromones` is allocated **only** when `BRAINS_MAW_ENABLED` is `True`, keeping `sim.pheromones.trails.shape` unchanged at baseline.

---

## 6. POP-6 & Checkpoint Invariants

- Every new per-colony attribute (`maw_brain_state`, `maw_desires`, `terrain_jobs`, `labor_assignments`) MUST be listed in `SLOT_SCRUB_SURFACES` in `sim/sandkings.py` and reset in `_deactivate_slot()`.
- `CHECKPOINT_VERSION = "2.16"` is preserved; all new fields on `Colony` and `SandKing` are `getattr`-guarded on checkpoint load.

---

## 7. DF Colony Sizing & $\phi$-Ratio Diminishing Returns (under `BRAINS_MAW_ENABLED`)

When `BRAINS_MAW_ENABLED` is `True` (baseline `False` stays byte-identical: 3 starting workers, `UNIT_CAP = 30`, flat `spawn_threshold`):

- **Higher Start, Tighter Cap:**
  - `BRAINS_START_WORKERS = 6` initial workers per colony (up from `3`).
  - `BRAINS_UNIT_CAP = 20` max units per colony (down from `UNIT_CAP = 30`), keeping per-unit DF facets and specialized labors meaningful.
- **$\phi$-Ratio Spawn Scaling ($\phi = (1 + \sqrt{5})/2 \approx 1.618034$):**
  - Each tier of `BRAINS_POP_TIER_STEP = 4` units above `BRAINS_START_WORKERS` multiplies `spawn_threshold` by $\phi$:
    `spawn_threshold *= PHI ** max(0.0, (len(colony.units) - BRAINS_START_WORKERS) / BRAINS_POP_TIER_STEP)`
  - Reaching the next equal-utility population tier costs $\phi\times$ the previous tier.
- **Inverse $\log_\phi$ Resource Utility (`phi_log_utility(amount, scale)`):**
  - `phi_log_utility(x, scale) = ln(1 + max(0, x) / scale) / ln(PHI)`
  - Used by the MAW noosphere (`_brains_maw_tick` / `MawDesires`) to value food, wood, and ore stockpiles with diminishing returns rather than linear hoarding.

---

## 8. Working Memory and Evolution Extensions from `..\brains`

Status: implemented behind off-by-default gates (REQ-034–037, UC-107), MAW and spawn; current measurements in 8.8. Basis: operator instruction 2026-12-21; brains commits `bc73637` and `4ef3c78`.

### 8.1 What ports and what does not

| brains piece | DRQ state | Disposition |
|---|---|---|
| `cortical_memory.CorticalMemory` | no incumbent | port as `sim/working_memory.py`, stdlib-only |
| hierarchical connectivity | n/a | do not adopt as default: brains ties loop-matched hierarchy with flat |
| `MotifPool` (cultural transfer) | no incumbent found | port, carried on delivered gifts |
| plateau mutation polarity | `unit_facets.growth_stress_polarity` is per-unit state, not mutation control | port onto MAW genome mutation |
| NEAT genome, speciation | `sim/neat.py` | do not port |
| capacity tiers, breath budget | `sim/spawn_subnetwork.py`, `sim/breath.py` | do not port |
| `MaskedPolicyAdapter` / `to_mask` | n/a | do not port: two node splits on one path zero the mask |

### 8.2 Gates

`MAW_WORKING_MEMORY_ENABLED`, `MAW_MOTIF_ENABLED`, `MAW_POLARITY_ENABLED`, and later `SPAWN_WORKING_MEMORY_ENABLED`. All default `False`, registered in `run_tests.py._GATE_NAMES`, byte-identical and RNG-identical when off.

### 8.3 Working memory (MAW first)

- One memory per living colony, flat connectivity (`hierarchical=False`), flat three-area state, reset on refounding, listed in `SLOT_SCRUB_SURFACES`, lazy and pickle-compatible.
- Cue (proposed): `A` = hostile contact near the maw, `B` = food discovery. It steps every tick and is read at the `MAW_BRAIN_INTERVAL` planner tick to bias `MawDesires`. An abstain (`None`) changes nothing.
- OPEN: brains showed retention over a delay, not that retention helps a colony. Acceptance therefore compares three arms on matched seeds: gate off, a plain last-cue variable, and the memory. The memory ships as default behaviour only if it differs from the last-cue arm in a stated outcome.

### 8.4 Evolution extensions

- Motif: on a delivered gift the recipient MAW may, with probability equal to its plasticity, blend its labor bias halfway toward the sender's.
- Polarity: stagnant colony fitness raises the MAW mutation rate, improvement lowers it, clamped. It uses the sim RNG only when its gate is on.
- The motif is `MawDesires.labor_bias`; polarity uses colony lifespan at refounding.

### 8.5 Spawn (optional, second phase)

Start only after the MAW three-arm comparison has a result.

### 8.6 Measured 2026-12-21 (seeds 71/72/73, 600 steps, MAW brain on)

- Food, units and survivors are identical for gate off, plain last-cue and working memory on all three seeds. The memory is not shown to help; it stays off by default.
- The bias does reach labor (seed 71, 300 steps: 12 of 36 planner assignments differ, mining moves to foraging, food unchanged; at bias 20, 33 differ and food halves).
- Cue A changes nothing in that run: only soldiers may take `combat`, and the combat count did not move.
- Spawn (8.5) is not built: the comparison gave no benefit to extend.
- Probes: `.tmp/compare_runs.py`, `.tmp/axis_probe.py`.
- Motif and polarity (800 steps, `.tmp/motif_polarity.py`): motif fired once across three seeds (seed 73, food 3027.5 to 4486.1, units 90 to 79); polarity fired once (seed 71, food 1875.0 to 1534.8, units 79 to 90). Both change the run when they fire; one event each shows no benefit or harm.

### 8.7 Enemy-cue recall (2026-12-21; supersedes the "Cue A changes nothing" line in 8.6 and the last-cue comparison there)

Held cue A now walks unladen workers farther than 8 cells back toward the maw. 600 steps, food / units (off, last-cue, memory):

| seed | off | last-cue | memory |
|---|---|---|---|
| 71 | 2147.6 / 72 | 1196.0 / 90 | 4023.4 / 96 |
| 72 | 3079.3 / 86 | 4523.8 / 93 | 2821.4 / 85 |
| 73 | 1909.4 / 75 | 1635.6 / 91 | 1035.1 / 69 |

The behaviour is live; no consistent benefit over either control. Stays off by default. Spawn (8.5) is closed as not built unless a benefit appears.

### 8.8 Ablation (2026-12-21; supersedes the spawn statements in 8.6 and 8.7)

600 steps, food / units. Earlier spawn figures were NOT TESTED: the food cue could never fire (fixed).

| seed | off | nudge only | recall only | both | spawn (fixed) |
|---|---|---|---|---|---|
| 71 | 2147.6 / 72 | 2147.6 / 72 | 4023.4 / 96 | 4023.4 / 96 | 1485.7 / 89 |
| 72 | 3079.3 / 86 | 3079.3 / 86 | 2821.4 / 85 | 2821.4 / 85 | 3799.3 / 95 |
| 73 | 1909.4 / 75 | 1909.4 / 75 | 1035.1 / 69 | 1035.1 / 69 | 2069.8 / 101 |

- The planner nudge changes no food or units outcome; the whole MAW effect is the recall walk.
- MAW recall: mixed (+1876, -258, -874 food).
- Spawn: food mixed (-662, +720, +160), units higher on all three (+17, +9, +26). Three seeds; not shown to be a benefit.
- Frost: none in three 2400-step runs.
- Scripts: `.tmp/ablation.py`, `.tmp/spawn_frost.py`.
