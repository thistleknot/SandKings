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
