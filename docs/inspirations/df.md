# Dwarf Fortress Inspirations & Implementation Receipts

Inventory of Dwarf Fortress (v53.10/53.11) mechanics extracted in [df_53_10_mechanics.md](../research/df_53_10_mechanics.md) and implemented across the DRQ simulation.

---

## 1. Unit Facets (Skills, Items, Preferences, Thoughts, Dispositions)

| DF Mechanic | DRQ Implementation | File & Symbol Receipts |
|---|---|---|
| **Skills & Rank Ladder** (`Dabbling`..`Master`, XP practice) | `LABOR_ROLES` (`mining`, `masonry`, `woodcutting`, `operate_pump`, `haul_water`, `farming`, `foraging`, `combat`, `crafting`), `xp in [0.0, 1.0]`, tier `0..5` | [unit_facets.py](../../sim/unit_facets.py): `UnitSkills`, `UnitSkills.practice`, `UnitSkills.tier`, `UnitSkills.tier_name` |
| **Tool / Item Inventory** (`pick`, `axe`, `bucket`, `spear`, `rations`, `tool`) | Bounded `max_items = 4` per unit with labor-speed bonuses | [unit_facets.py](../../sim/unit_facets.py): `UnitItems`, `UnitItems.add`, `UnitItems.remove`, `UnitItems.bonus_for` |
| **Preferences** (outdoors, waterworks, mining, solitary, combat) | Signed affinity `[-1.0, 1.0]` mapped to labor roles | [unit_facets.py](../../sim/unit_facets.py): `UnitPreferences`, `UnitPreferences.affinity_for_labor` |
| **Thoughts** (`DAMP_WARNING`, `WARM_WARNING`, `WORK_COMPLETED`, `UNDER_PRESSURE`, `WELL_FED`) | Bounded ring buffer (`maxlen = 8`) of `(tag, valence, step)` | [unit_facets.py](../../sim/unit_facets.py): `UnitThought`, `UnitFacets.add_thought`, `UnitFacets.mean_thought_valence` |
| **Dispositions & Stress** (`stress_vulnerability`, `hard_work`, `bravery`, `orderliness`) | Normalized `[0.0, 1.0]` traits + `stress` accumulation | [unit_facets.py](../../sim/unit_facets.py): `UnitDisposition`, `UnitDisposition.apply_stress`, `UnitFacets` |
| **Lazy Unit Attachment** | Attaches `UnitFacets` to units when `BRAINS_MAW_ENABLED` is active | [sandkings.py](../../sim/sandkings.py): `SandKingsSimulation._ensure_unit_facets` |

---

## 2. Dwarf-Therapist Labor Optimizer (Box-Cox + Normal Standardization)

| DF Mechanic | DRQ Implementation | File & Symbol Receipts |
|---|---|---|
| **Box-Cox Power Transform & Normal Z-Score** | Pure-NumPy MLE `lambda in [-2.0, 2.0]` + `(y - mean)/std` | [labor_optimizer.py](../../sim/labor_optimizer.py): `box_cox_transform`, `normal_standardize`, `build_facet_matrix` |
| **Per-MAW Labor Desires & Greedy Assignment** | `MawDesires` goal biases + facet-to-labor weight matrix `score_units` -> `optimize_labors` | [labor_optimizer.py](../../sim/labor_optimizer.py): `MawDesires`, `MawDesires.set_goal`, `score_units`, `optimize_labors` |
| **$\phi$-Ratio Diminishing Returns on Stockpiles** | $\log_\phi(1 + R / \text{scale})$ valuation for food, wood, and ore | [labor_optimizer.py](../../sim/labor_optimizer.py): `PHI`, `phi_log_utility`, `MawDesires.update_resource_desires` |

---

## 3. Colony Sizing, Spawn Economy & Noosphere Planner (MAW)

| DF Mechanic | DRQ Implementation | File & Symbol Receipts |
|---|---|---|
| **Higher Starting Core, Tighter Max Cap** (DF 7→12 start, 200→50 cap analog) | `BRAINS_START_WORKERS = 6` (vs 3), `BRAINS_UNIT_CAP = 20` (vs `UNIT_CAP = 30`) | [sandkings.py](../../sim/sandkings.py): `BRAINS_START_WORKERS`, `BRAINS_UNIT_CAP`, `SandKingsSimulation.__init__`, `SandKingsSimulation.step` |
| **$\phi$-Ratio Exponential Spawn Cost** | Each `+4` units above `BRAINS_START_WORKERS` multiplies `spawn_threshold` by $\phi \approx 1.618$ | [sandkings.py](../../sim/sandkings.py): `PHI`, `BRAINS_POP_TIER_STEP`, `SandKingsSimulation.step` |
| **MAW Cognitive Brain Tick** | Coarse-cadence (`MAW_BRAIN_INTERVAL = 25`) noosphere step: `Brain` -> `MawDesires` -> `optimize_labors` -> terrain jobs | [sandkings.py](../../sim/sandkings.py): `SandKingsSimulation._brains_maw_tick`; [cognitive_brain.py](../../sim/cognitive_brain.py): `Brain` |
| **Spawn Pheromone Sub-Networks** | Fast-tick micro-networks reading `3x3x3` terrain/water + `work_pheromones` | [spawn_subnetwork.py](../../sim/spawn_subnetwork.py): `SpawnSubnetwork`, `AppendageState`, `sense_local_pheromones`, `emit_task_pheromone`; [sandkings.py](../../sim/sandkings.py): `SandKingsSimulation._step_spawn_subnetwork` |

---

## 4. Terrain Modification, Damp/Warm Stone Gates & Water Works

| DF Mechanic | DRQ Implementation | File & Symbol Receipts |
|---|---|---|
| **Designations (`dig`, `channel`, `dike`, `bridge`, `reservoir`)** | MAW plans terrain-modification jobs emitted onto `work_pheromones` | [sandkings.py](../../sim/sandkings.py): `SandKingsSimulation._plan_colony_terrain_jobs` |
| **Damp & Warm Stone Safety Gates** (`DIG_CANCEL_DAMP`, `DIG_CANCEL_WARM`) | Adjacent water `> 0.5` or hazard blocks dig designation & logs thought warnings | [sandkings.py](../../sim/sandkings.py): `SandKingsSimulation._plan_colony_terrain_jobs`, `SandKingsSimulation._step_spawn_subnetwork` |
| **Hydrology & Water Depth** | 3D water field + siphon/pump/dike interactions | [sandkings.py](../../sim/sandkings.py): `HYDRO_SOURCES_ENABLED`, `SandKingsSimulation._step_spawn_subnetwork` |

---

## 5. Workshops (Zerg Brood-Organs) & Tool Crafting

| DF Mechanic | DRQ Implementation | File & Symbol Receipts |
|---|---|---|
| **Workshops (Craftdwarf / Carpenter / Metalsmith)** | Zerg-themed `BroodOrgan` structures: `tool_gland`, `hydro_siphon`, `morph_chamber` | [workshops.py](../../sim/workshops.py): `BroodOrgan`, `ORGAN_TYPES`, `place_organ`, `tend_organ`, `serialize_organs`, `deserialize_organs` |
| **Native Tool Recipes (`pick`, `axe`, `bucket`)** | `CRAFT_RECIPES` consuming `copper` ore and `wood` | [tech.py](../../sim/tech.py): `CRAFT_RECIPES`, `METAL_PICK_BONUS`; [workshops.py](../../sim/workshops.py): `ORGAN_RECIPES`, `_can_afford`, `_consume` |
| **Woodcutting & Tool Bonuses** | `woodcutting` labor + `pick`/`axe`/`bucket` speed multipliers | [sandkings.py](../../sim/sandkings.py): `BRAINS_WORKSHOPS_ENABLED`, `SandKingsSimulation._brains_maw_tick` |

---

## 6. Research Provenance

- Binary string extraction & open reverse-engineering items: [df_53_10_mechanics.md](../research/df_53_10_mechanics.md)
- Governing architecture & invariants spec: [SPEC_MAW_BRAINS_DF.md](../specs/SPEC_MAW_BRAINS_DF.md)
