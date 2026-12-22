# File ontology

## Planned TheCity integration — 2026-12-21

- `sim/sandkings.py :: SandKingsSimulation._farm_step` and keeper sow path produce trial records keyed by plot and founding identity (REQ-031, UC-105).
- `sim/sandkings.py :: SandKingsSimulation._grow_crops`, end-step reconciliation, `_check_maw_deaths`, and `_deactivate_slot` update outcomes and retire holders (REQ-031).
- `sim/sandkings.py :: SandKingsSimulation._dispatch_gift`, `_deliver_gift`, `_resolve_diplomacy`, and end-step reconciliation select and resolve food tribute, relay claims and link observed outcomes (REQ-031–033, UC-104/105).
- `sim/live_view.py :: build_saga_entries` and `sim/chronicle.py :: write_saga` present recorded choice evidence (REQ-033).
- These additions are planned and require verification; detailed rules and test commands are in `.tmp/plan.md`.

Brownfield AST inventory, 2026-12-21. Top-level declarations only; inputs are function signatures, processes are source docstrings where present, and outputs are annotated returns where present. Missing annotations or descriptions are **OPEN**, not inferred guarantees. Constants include uppercase assignment targets. See source for method-level contracts.

## `sim/1pageskirmish.py`

Module purpose: OPEN; inspect source.

**Constants:** none detected.

- Class `Colors` — process and interface OPEN; inspect class source
- Class `Action` — process and interface OPEN; inspect class source
- Class `WoundEffect` — process and interface OPEN; inspect class source
- Class `TerrainType` — process and interface OPEN; inspect class source
- Class `WeaponType` — process and interface OPEN; inspect class source
- Class `UnitType` — process and interface OPEN; inspect class source
- Class `Unit` — process and interface OPEN; inspect class source
- Class `Weapon` — process and interface OPEN; inspect class source
- Class `Game` — process and interface OPEN; inspect class source
- Function `create_advanced_units()` — process: Create units with Phase 3 special rules; output: `unannotated`.
- Function `main()` — process: process OPEN; inspect source; output: `unannotated`.

## `sim/breath.py`

SPEC_BREATH — the Breathing Net. Evolvable neural capacity (brain_hidden, read_reach) as a FLOATING (mean, sdev)

**Constants:** `BREATH_ENABLED`, `BREATH_MEAN_PULL`, `BREATH_SOFT_MARGIN`, `_POP`.

- Function `_soft_bound(v: float, lo: float, hi: float, margin: float)` — process: Semi-permeable membrane (NOT a hard clamp): inside [lo,hi] pass through; beyond, tanh-squash the overshoot; output: `float`.
- Function `breathe(current: float, mean: float, sdev: float, soft_lo: float, soft_hi: float, rng=_r)` — process: SPEC_BREATH BR1: propose the next capacity. (1) float toward the population mean; (2) log-damp the step so big; output: `int`.
- Class `PopulationBreath` — SPEC_BREATH BR2: a rolling EMA of a trait's (mean, sdev) across the living colonies — the 'quasi-static mean
- Function `observe_population(name: str, values)` — process: Update the floating (mean, sdev) for a named trait across the living colonies (gated caller).; output: `None`.
- Function `sample_trait(name: str, current, soft_lo, soft_hi, rng=_r)` — process: SPEC_BREATH BR3: breathe one mutation of a named trait, throttled by the shared compute budget — DERIVED, no; output: `int`.

## `sim/chronicle.py`

Dynasties & Chronicle (SPEC_DYNASTIES.md D1-D5).

**Constants:** `_ONSETS`, `_VOWELS`, `_CODAS`, `ROW_CAP`, `PRUNE_KEEP_SALIENCE`, `SALIENCE`, `EPITHET_RULES`, `FOUNDER_EPITHET`, `ROMAN`.

- Function `make_house_name()` — process: One two-part house name from the shared random stream (D1).; output: `str`.
- Function `house_label(house: str, generation: int=1, epithet: str='')` — process: Display form: 'Vex-Karn II, the Oath-Broken' (D1/D2).; output: `str`.
- Function `salience_of(text: str)` — process: Score a chronicle row by the D4 table (default 1).; output: `int`.
- Function `prune(rows: List[Tuple[int, str, int]])` — process: Cap the chronicle: drop the lowest-salience, oldest rows first,; output: `List[Tuple[int, str, int]]`.
- Function `derive_epithet(rows: List[Tuple[int, str, int]], house: str, founded_step: int)` — process: D2: judge a reign - the dominant deed class of the dead maw's rows.; output: `str`.
- Function `saga_rows(rows: List[Tuple[int, str, int]], min_salience: int=4, limit: int=40)` — process: D5: the readable-history selection - most recent `limit` rows at; output: `List[Tuple[int, str, int]]`.
- Function `write_saga(sim, path: str)` — process: D11: export the full chronicle as a readable text saga.; output: `int`.

## `sim/codex.py`

The Codex: the awakened colonies read, and learn (SPEC_CODEX.md).

**Constants:** `_HERE`, `_ROOT`, `GLOVE_PATH`, `CORPUS_DIR`, `GLOVE_TOP`, `CORPUS_MAX_PASSAGES`, `LESSONS`, `LESSON_KEYWORDS`, `LESSON_EFFECT`, `CODEX_NUDGE`, `CODEX_INTERVAL`, `_GLOVE`, `_TOKEN`.

- Function `_load_glove()` — process: Load (once) the top-N GloVe word vectors; {} if the cache absent.; output: `Dict[str, np.ndarray]`.
- Function `_tokens(text: str)` — process: process OPEN; inspect source; output: `List[str]`.
- Function `embed(text: str)` — process: L2-normalized mean of in-vocab word vectors; None if none hit.; output: `Optional[np.ndarray]`.
- Function `infer_lesson(text: str)` — process: Keyword-vote a lesson for an untagged passage (CX2).; output: `str`.
- Class `Codex` — The read-only library. Built from files; never pickled (CX5).
- Function `apply_lesson(genome, lesson: str, scale: float=1.0)` — process: CX4: bounded genome nudge; returns the attrs it moved.; output: `List[str]`.

## `sim/cognitive_brain.py`

Stdlib-only cognitive brain architecture ported from ..\brains\brain_llm.py (C-001).

**Constants:** `DIM`, `ACTIONS`.

- Function `embed(text, dim=DIM)` — process: Hashed bag-of-words embedding, L2-normalized.; output: `unannotated`.
- Function `cosine(a, b)` — process: Dot product / cosine similarity for L2-normalized vectors.; output: `unannotated`.
- Function `_is_grid_pos(pos)` — process: process OPEN; inspect source; output: `unannotated`.
- Function `hazard_cell(obs)` — process: Extract adjacent hazard coordinate if present in a grid observation.; output: `unannotated`.
- Class `DefaultGridWorld` — Minimal deterministic grid world for standalone Brain verification.
- Class `SensoryEncoder` — Occipital / temporal / parietal: raw signals -> feature vectors.
- Class `Amygdala` — Salience / priority scorer: flags high-stakes cues.
- Class `Oscillators` — Neural oscillations: rhythmic excitability windows per band.
- Class `Thalamus` — Route novel or terminal observations and salient hazards to memory.
- Class `Workspace` — Global workspace (GWT): one broadcast slot shared across modules.
- Class `Hippocampus` — Episodic retrieval with consolidation into long-term prototypes.
- Class `PrefrontalCortex` — Working memory + planning + inhibitory gating.
- Class `BasalGanglia` — RL policy head: Q-values + TD-error.
- Class `Cerebellum` — Learned forward model: predicts next state, corrects on error.
- Class `Brainstem` — Runtime health daemon: sleep trigger + watchdog.
- Class `Brain` — Wires brain regions into one loop: sense -> route -> act -> learn.

## `sim/cognitive_ml.py`

ML/LLM correlates for cognitive_brain.Brain (outside cognitive_brain.py per C-001).

**Constants:** `DEFAULT_EMBED_MODEL`, `DEFAULT_SLM_MODEL`, `_QUESTION_TEMPLATES`.

- Function `_l2_normalize(vec)` — process: process OPEN; inspect source; output: `unannotated`.
- Function `_ollama_client()` — process: process OPEN; inspect source; output: `unannotated`.
- Function `_default_ollama_embed(model: str, text: str)` — process: process OPEN; inspect source; output: `list[float]`.
- Function `_default_ollama_generate(model: str, prompt: str)` — process: process OPEN; inspect source; output: `str`.
- Class `OllamaEmbedder` — Cached, L2-normalized local embedding correlate with deterministic offline fallback.
- Class `OllamaLanguageAdapter` — Small local SLM surface realizer and directive parser with fail-soft fallback.
- Function `_cosine(a, b)` — process: process OPEN; inspect source; output: `unannotated`.
- Function `_obs_features(obs, vec, max_candidates=12.0, max_slots=5.0)` — process: process OPEN; inspect source; output: `unannotated`.
- Class `PersistentHippocampus` — SQLite-backed episodic retrieval and prototype consolidation store.
- Class `TorchPolicyHead` — 2-layer MLP Q-policy head (BasalGanglia correlate) using PyTorch.
- Class `TorchCerebellum` — Neural forward-model & epistemic surprise predictor.
- Class `EpistemicThalamus` — Thalamus correlate that also routes high-surprise epistemic events.

## `sim/colony_learner.py`

Colony posture learner: tabular TD(0) over a coarse economic state.

**Constants:** `LEARN_INTERVAL`, `LEARN_RATE`, `EPSILON_START`, `EPSILON_FLOOR`, `EPSILON_DECAY`, `POSTURES`, `POP_WEIGHT`, `REPLAY_CAP`, `DREAM_REPLAYS`, `HOARD_BONUS`, `HOARD_TARGET`.

- Function `observe_state(sim, colony, hoard_shaping: bool=False)` — process: Coarse state: (season, food-band, threat-band, farms>0, oasis-held).; output: `Tuple`.
- Class `ColonyLearner` — One colony's Q-table, epsilon, and pending TD transition.

## `sim/cpu_cap.py`

Cap the game process to N CPU cores so it doesn't hog the whole box.

**Constants:** none detected.

- Function `cap_cpu(n)` — process: Pin this process to at most `n` cores. n<=0/None => no cap. Prints what it actually did.; output: `None`.

## `sim/dashboard.py`

The Keeper's Console: a read-only web view of the terrarium (Round 9).

**Constants:** `GARAGE_SPECIES`, `_ASSET_DIR`, `_PALETTE`, `CONSOLE_HTML`.

- Function `_palette_lut()` — process: process OPEN; inspect source; output: `np.ndarray`.
- Function `build_state(sim: SandKingsSimulation)` — process: DB3: pure JSON snapshot of the terrarium (no mutation).; output: `Dict`.
- Function `_maw_max()` — process: process OPEN; inspect source; output: `float`.
- Function `_mood(sim: SandKingsSimulation, colony: Colony)` — process: process OPEN; inspect source; output: `str`.
- Function `render_frame_png(sim: SandKingsSimulation, scale: int=640)` — process: DB4: top-down PNG via numpy + PIL; no pygame, no display.; output: `bytes`.
- Function `build_grid(sim: SandKingsSimulation, zmax: Optional[int]=None)` — process: SPEC_DASHBOARD: a compact top-down surface grid for the browser's own tile renderer — integers,; output: `Dict`.
- Function `build_voxels(sim: SandKingsSimulation, zmax: Optional[int]=None, surface: bool=False, volume: bool=False)` — process: SPEC_DASHBOARD DB11/DB13/DB14: the 3D volume for the isometric view (the top-down grid collapses z).; output: `Dict`.
- Function `_greedy_merge_2d(grid: np.ndarray)` — process: Classic greedy-meshing rectangle merge: a 2D grid of face-type ids (0 = no face here); output: `List[Tuple[int, int, int, int, int]]`.
- Function `build_voxel_mesh(sim: SandKingsSimulation, zmax: Optional[int]=None)` — process: SPEC_DASHBOARD DB16 (Blueprint/Cutaway mode): a greedy-meshed, 4-layer isometric mesh,; output: `Dict`.
- Class `TerrariumRunner` — DB2: owns the sim + a background stepping thread behind one lock.
- Function `create_app(runner: TerrariumRunner, start_caster: bool=True)` — process: Build the FastAPI app around a runner. Import-safe (no server).; output: `unannotated`.
- Function `main()` — process: process OPEN; inspect source; output: `unannotated`.

## `sim/dialogue.py`

Dialogue: human <-> sandking conversation over the shared embedding

**Constants:** `DIALOGUE_NUDGE`, `_STOP`, `_SYNONYMS`, `_ANCHOR_VECS`, `_STANCE`.

- Function `_anchor_vectors()` — process: Embed each anchor seed once in the shared space (DL1).; output: `Dict[str, np.ndarray]`.
- Function `interpret(text: str)` — process: DL1: map the human's words to the nearest anchor concept.; output: `Optional[str]`.
- Function `_word(anchor: str)` — process: process OPEN; inspect source; output: `str`.
- Function `compose_reply(colony, sim, heard: Optional[str])` — process: DL2: a perspective line from disposition x environment x heard.; output: `str`.

## `sim/ensemble_embed.py`

SPEC_ENSEMBLE_EMBED — a learned, universal-geometry mixture of frozen embedding members feeding the Tongue's

**Constants:** `ENSEMBLE_EMBED_ENABLED`, `ENSEMBLE_ANCHORS`, `ENSEMBLE_FLOOR`, `ENSEMBLE_ROSTER`, `ENSEMBLE_PATH`.

- Class `EnsembleBundle` — SPEC_ENSEMBLE_EMBED Structural [value]: the stacked frozen members the npz holds — what the runtime loads.
- Function `relative_representation(raw: np.ndarray, anchor_ids: List[int])` — process: SPEC_ENSEMBLE_EMBED: the alignment primitive (pure) — each token row → its cosine similarities to the anchor; output: `np.ndarray`.
- Function `load_ensemble(path: Optional[str]=None)` — process: Load ensemble_embed.npz, or None if absent/unreadable (the caller falls back to the GloVe seed). Mirrors; output: `Optional[EnsembleBundle]`.
- Function `save_ensemble(bundle: EnsembleBundle, path: Optional[str]=None)` — process: Persist a bundle to npz (offline builder). Resolves ENSEMBLE_PATH at call time.; output: `None`.
- Function `build_mixture(members: np.ndarray)` — process: SPEC_ENSEMBLE_EMBED Structural: construct the runtime MixtureEmbedding from stacked frozen members.; output: `unannotated`.

## `sim/fit_constants.py`

Fit Constants — a learned demonstrator for the four semi-permeable knobs.

**Constants:** `BOUNDS`, `KNOB_ORDER`, `BASELINE_VECTOR`, `W_LIVE`, `W_DIV`, `W_VAR`, `WEATHER_VAR_REF`, `SEARCH_SEED`, `N_ITERS`, `N_SEEDS`, `STEPS`, `SAMPLE`, `DB_PATH`, `FEASIBLE_MODES`, `_GUARDED_GLOBALS`, `PROFILE_SPECS`, `_EPISODE_RUNS`.

- Function `objective_components(alive_frac, mode_counts, sun_series)` — process: Pure function: compute (liveness, diversity, variance) from telemetry.; output: `unannotated`.
- Function `objective_scalar(liveness, diversity, variance)` — process: Pure function: weighted sum of three components.; output: `unannotated`.
- Function `run_episode(vector, seed, steps=None, sample=None)` — process: Run ONE fresh seeded headless episode; return (alive_frac, mode_counts, sun_series).; output: `unannotated`.
- Function `vector_hash(vector)` — process: Stable hex digest of vector (checkpoint key helper).; output: `unannotated`.
- Function `_open_checkpoint(db_path)` — process: Open sqlite checkpoint; CREATE TABLE IF NOT EXISTS.; output: `unannotated`.
- Function `evaluate_episode(vector, seed, conn)` — process: Checkpoint-guarded single-episode evaluation.; output: `unannotated`.
- Function `evaluate_candidate(vector, seeds, conn)` — process: Average objective (and components) over N_SEEDS distinct seeded episodes.; output: `unannotated`.
- Function `_propose(proposer)` — process: One random candidate uniformly within BOUNDS (private RNG instance).; output: `unannotated`.
- Function `_save_globals(sk)` — process: Save all 7 guarded globals from sandkings module.; output: `unannotated`.
- Function `_restore_globals(sk, saved)` — process: Restore all 7 guarded globals to sandkings module.; output: `unannotated`.
- Function `run_search(n_iters=N_ITERS, seeds=None, conn=None)` — process: Keep-if-improved hill-climb from the inert baseline.; output: `unannotated`.
- Function `_report(base_obj, base_comps, incumbent, inc_obj, inc_comps)` — process: Print table comparing inert baseline vs fitted incumbent.; output: `unannotated`.
- Function `fit(n_iters=N_ITERS, n_seeds=N_SEEDS, db_path=DB_PATH)` — process: Top-level entry: save globals, run search, ALWAYS restore, report.; output: `unannotated`.

## `sim/fol_tongue.py`

SPEC_FOL_TONGUE — communication as subject-predicate-object triplets + FOL qualifiers.

**Constants:** `FOL_TONGUE_ENABLED`, `FOL_ROLE_TOKENS`, `FOL_TRIPLET_PATH`, `QUANT_MASK`, `NEG_FLAG`, `_FORALL_DET`, `_EXISTS_DET`, `_NEG_WORDS`, `_STOP`.

- Function `quantifier_code(subj_span: str, pred_span: str)` — process: Pure NL->FOL form detection: read the SUBJECT's determiner for the quantifier and the PREDICATE for negation,; output: `int`.
- Function `wordnet_canonicalizer(vocab: List[str])` — process: Return a pure span->vocab-id canonicalizer backed by a PRECOMPUTED WordNet reverse index — the fixed; output: `Callable[[str], int]`.
- Function `default_extractor()` — process: One reusable OpenIEExtractor with ENTAILMENT OFF — the natural-logic paraphrase explosion is the slow step and; output: `unannotated`.
- Function `decode_to_triplets(text: str, canon: Callable[[str], int], extractor=None)` — process: Pure NL->FOL boundary: run triplet-extract over `text`, canonicalize each span to a vocab id, keep triplets; output: `List[FolTriplet]`.
- Function `build_store(corpus, canon: Callable[[str], int], extractor=None)` — process: Offline: decode a wikitext corpus (iterable of passage strings) into the frozen triplet store. Reuses ONE; output: `FolTripletStore`.
- Function `save_store(store: FolTripletStore, path: str=FOL_TRIPLET_PATH)` — process: process OPEN; inspect source; output: `None`.
- Function `load_store(path: str=FOL_TRIPLET_PATH)` — process: Load fol_triplets.npz, or None if absent/unreadable (the gate then stays off — byte-identical). Pure I/O; output: `Optional[FolTripletStore]`.
- Function `format_triplet(vocab: List[str], row, conf: float, quant: int=QUANT_NONE)` — process: Render one decoded triplet as the keeper's FOL line, now with Increment-2 QUANTIFIERS and NEGATION:; output: `str`.
- Function `action_triplet(subj_id: int, pred_id: int, obj_id: int, quant: int=QUANT_NONE)` — process: Increment 2 (colony action cross-train): wrap a colony's OWN executed action as a first-class FolTriplet; output: `FolTriplet`.

## `sim/hive_mind_monitor.py`

Hive mind monitor: concept probes, thoughts, and decision logging.

**Constants:** `PROBE_LR`, `PROBE_ACC_DECAY`, `THOUGHT_MIN_P`, `THOUGHT_MIN_ACC`, `THOUGHT_MAX`, `THOUGHT_CAPS_P`, `DECISION_LOG_LEN`, `HIDDEN_DIM`, `ANCHOR_SEEDS`, `_VOCAB_PATH`, `VOCABULARY`.

- Function `_load_vocabulary()` — process: Embedding-derived clusters (M9); seed-only fallback when missing.; output: `Dict[str, List[str]]`.
- Function `word_for(anchor: str, p: float)` — process: Cluster word scaled by decoded probability: mild neighbor near the; output: `str`.
- Function `build_context(unit, colony, sim)` — process: One pass of the shared measurements every M1 predicate reads.; output: `Dict[str, float]`.
- Function `_political(sim, colony, key: str)` — process: Colony-level relation facts for the P14/M15 anchors (guarded).; output: `bool`.
- Function `_tongue_enabled()` — process: SPEC_TONGUE: read the sim gate at runtime without a hard import cycle (sandkings is already loaded).; output: `bool`.
- Function `ground_truths(ctx: Dict)` — process: The M1 lexicon evaluated on one unit's context.; output: `Dict[str, bool]`.
- Function `instincts_for(unit, colony, sim)` — process: Ground-truth-active anchors as seed words, lexicon order (M3).; output: `List[str]`.
- Function `compose_utterance(unit, colony, sim, max_words: int=4)` — process: K12: a breached unit's active anchors rendered as speech.; output: `str`.
- Class `ConceptProbe` — Online logistic readout of the soldier hidden state for one anchor.
- Class `HiveMindMonitor` — Per-colony translation layer: probes, thoughts, decision log.

## `sim/iso_sprites.py`

The sprite forge: procedurally baked pixel-art for the ISO view (R36).

**Constants:** `_CACHE`, `_BEAST_BUILDERS`.

- Function `_shade(color, factor)` — process: process OPEN; inspect source; output: `unannotated`.
- Function `_rng(*key)` — process: process OPEN; inspect source; output: `random.Random`.
- Function `_diamond_points(tw: int, th: int, cy: int=0)` — process: Top-face diamond of an iso cube whose top-left bbox corner is 0,0.; output: `unannotated`.
- Function `forge_cube(voxel_value: int, tw: int, zs: int)` — process: One iso terrain cube: top diamond + left/right faces + detail.; output: `'pygame.Surface'`.
- Function `forge_water(tw: int)` — process: Translucent flood-water diamond (W1 inundation surface).; output: `'pygame.Surface'`.
- Function `forge_flame(tw: int)` — process: process OPEN; inspect source; output: `'pygame.Surface'`.
- Function `forge_bug(caste: str, tint: Tuple[int, int, int], tw: int)` — process: A sand king: segmented bug body, colony-tinted (R36).; output: `'pygame.Surface'`.
- Function `forge_maw(tint: Tuple[int, int, int], tw: int)` — process: The queen: a fleshy mound with a dark maw-mouth.; output: `'pygame.Surface'`.
- Function `forge_beast(species: str, tw: int)` — process: One wild beast sprite; every BEAST_GLYPHS species is covered.; output: `'pygame.Surface'`.
- Function `forge_cursor(tw: int)` — process: process OPEN; inspect source; output: `'pygame.Surface'`.

## `sim/labor_optimizer.py`

Pure-NumPy Box-Cox & normal-distribution Dwarf-Therapist labor optimizer.

**Constants:** `FACET_DIM`, `PHI`, `_LOG_PHI`.

- Function `phi_log_utility(amount: float, scale: float=30.0)` — process: Inverse log_phi utility: each +1 equal-utility tier costs phi x more.; output: `float`.
- Function `box_cox_transform(x: np.ndarray, lam: Optional[float]=None, eps: float=1e-06)` — process: Pure-NumPy Box-Cox power transform with MLE lambda selection.; output: `Tuple[np.ndarray, float]`.
- Function `normal_standardize(y: np.ndarray)` — process: Zero-mean, unit-variance standardization with degenerate-column guard.; output: `np.ndarray`.
- Function `_default_facet_labor_matrix()` — process: Build baseline (FACET_DIM, K_labors) weight matrix mapping facets -> labors.; output: `np.ndarray`.
- Class `MawDesires` — Per-MAW interpretation of the labor optimizer grid (weights, goals, quotas).
- Function `build_facet_matrix(units_facets: Sequence[UnitFacets])` — process: Convert unit facets sequence into an (N_units, FACET_DIM) float64 matrix.; output: `np.ndarray`.
- Function `score_units(units_facets: Sequence[UnitFacets], desires: MawDesires)` — process: Standardize facets via Box-Cox + normal z-score, then compute MAW weighted sum.; output: `np.ndarray`.
- Function `optimize_labors(units_facets: Sequence[UnitFacets], desires: MawDesires, quotas: Optional[Dict[str, int]]=None, allowed_roles_per_unit: Optional[Sequence[Sequence[str]]]=None)` — process: Assign each unit index to its highest-suitability labor subject to MAW quotas.; output: `Dict[int, str]`.

## `sim/live_view.py`

Live pygame viewer for the Sand Kings simulation.

**Constants:** `HUD_WIDTH`, `DEFAULT_CELL_SIZE`, `DEFAULT_STEPS_PER_SECOND`, `MAX_STEPS_PER_FRAME`, `MIRROR_MIN_MS`, `RETREAT_BORDER_COLOR`, `RETREAT_FILL_FACTOR`, `MAX_WINDOW`, `TERRITORY_TINT`, `DEPTH_SHADE_FACTOR`, `DEPTH_SHADE_MIN`, `VOID_COLOR`, `MAW_COLOR`, `HUD_BG`, `HUD_FG`, `EVENT_LINES`, `GLYPH_BG_DIM`, `GLYPH_MIN_CELL`, `LEGEND_SIDEBAR_W`, `GLYPHS`, `FIRE_GLYPH`, `FIRE_COLOR`, `POISON_GLYPH`, `POISON_COLOR`, `SIEGE_TOWER_GLYPH`, `SIEGE_TOWER_COLOR`, `PROPHET_COLOR`, `SOOTHSAYER_COLOR`, `SIGN_SKY`, `BEAST_GLYPHS`, `BEAST_PREDATORS`, `PREDATOR_COLOR`, `NEUTRAL_BEAST_COLOR`, `TAMED_BEAST_COLOR`, `BEAST_COLOR`, `FISH_GLYPHS`, `FISH_COLOR`, `FISH_MAX`, `FISH_PER`, `BOAT_GLYPH`, `BOAT_COLOR`, `CARVE_COLORS`, `COPPER_TINT`, `UNIT_GLYPHS`, `MAW_GLYPH`, `TERRAIN_GLYPH_DIM`, `EVENT_TINTS`, `PHEROMONE_OVERLAYS`, `PHEROMONE_BRIGHTNESS`, `VOXEL_LEGEND`, `LEGEND_LINE_H`, `LEGEND_TOP`, `LEGEND_LEFT`.

- Class `ViewMode` — process and interface OPEN; inspect class source
- Class `RenderStyle` — process and interface OPEN; inspect class source
- Function `build_voxel_palette()` — process: (256, 3) uint8 LUT mirroring Visualizer.render_z_slice colors exactly.; output: `np.ndarray`.
- Function `oasis_blend(world, colors: np.ndarray)` — process: Blend oasis-disc columns 35% toward teal (spec R23); both view modes.; output: `np.ndarray`.
- Function `slice_color_array(world: VoxelWorld, colonies: List[Colony], z_level: int)` — process: (w, h, 3) uint8 color array for one z-slice: voxel LUT + territory tint.; output: `np.ndarray`.
- Function `depth_shade(delta: int)` — process: Brightness multiplier for terrain `delta` z-levels below the view level.; output: `float`.
- Function `iso_metrics(w: int, h: int, depth: int, area_w: int, area_h: int)` — process: R36: largest even tile width whose dimetric projection fits the; output: `Tuple[int, int, int, int, int]`.
- Function `iso_project(x: int, y: int, z: int, tw: int, zs: int, ox: int, oy: int)` — process: R36 dimetric transform: +x runs down-right, +y down-left, +z up.; output: `Tuple[int, int]`.
- Function `topdown_cells(world: VoxelWorld, z_level: int)` — process: Per-column look-down data at z_level (spec R12/R18).; output: `unannotated`.
- Function `topdown_color_array(world: VoxelWorld, colonies: List[Colony], z_level: int)` — process: (w, h, 3) uint8 DF-style top-down view at z_level (spec R12).; output: `np.ndarray`.
- Function `unit_visible_depth(world: VoxelWorld, position: Tuple[int, int, int], z_level: int)` — process: Depth below z_level at which a unit is visible top-down (spec R13).; output: `Optional[int]`.
- Function `pheromone_overlay_array(pheromones, colonies: List[Colony], z_level: int, ptype: PheromoneType)` — process: (w, h, 3) uint8 additive glow of one pheromone type at a z-slice.; output: `np.ndarray`.
- Function `storm_haze_array(shape_wh: Tuple[int, int])` — process: (w, h, 3) uint8 flickering sand speckle for active storms (spec T12).; output: `np.ndarray`.
- Function `unit_draw_color(colony_color: Tuple[int, int, int], retreating: bool)` — process: (fill, border) for a unit marker; retreating units dim + magenta border.; output: `Tuple[Tuple[int, int, int], Tuple[int, int, int]]`.
- Function `hud_text_color(color: Tuple[int, int, int])` — process: A colony color made legible on the dark HUD panel (spec R19).; output: `Tuple[int, int, int]`.
- Function `event_tint(message: str)` — process: HUD color for a drama-feed message (spec R19).; output: `Tuple[int, int, int]`.
- Function `hp_bar(fraction: float, width: int=8)` — process: Text health bar like [====....] (full-height block glyphs overflow; output: `str`.
- Function `_breakout_target(view)` — process: BRK-C target rule: inspected unit/maw's colony, else the living; output: `Optional[Colony]`.
- Function `build_hud_entries(sim: SandKingsSimulation, sps: float, paused: bool, z_level: int, capturing: bool, view_mode: ViewMode=ViewMode.TOPDOWN, overlay: Optional[PheromoneType]=None)` — process: HUD content as (text, color) pairs: state, colonies, drama feed (R19).; output: `List[Tuple[str, Tuple[int, int, int]]]`.
- Function `build_saga_entries(sim: SandKingsSimulation)` — process: The saga screen (D5): the chronicle rendered as readable history.; output: `List[Tuple[str, Tuple[int, int, int]]]`.
- Function `column_inhabitants(sim: SandKingsSimulation, x: int, y: int)` — process: Everything living at column (x, y), highest z first (R32).; output: `List[Tuple[str, object]]`.
- Function `target_alive(sim: SandKingsSimulation, target)` — process: R33: object references validated per frame, never stale indices.; output: `bool`.
- Function `target_position(target)` — process: process OPEN; inspect source; output: `Tuple[int, int, int]`.
- Function `build_inspect_entries(sim: SandKingsSimulation, target)` — process: R33 inspect panel content as (text, color) pairs. Pure: no pygame.; output: `List[Tuple[str, Tuple[int, int, int]]]`.
- Function `build_look_entries(sim: SandKingsSimulation, x: int, y: int, z: int)` — process: R32: what the look cursor sees at its cell. Pure: no pygame.; output: `List[Tuple[str, Tuple[int, int, int]]]`.
- Function `build_legend_entries()` — process: R34: the legend, enumerated from the LIVE glyph dicts so nothing; output: `List[Tuple[str, Tuple[int, int, int]]]`.
- Function `build_legend_sections()` — process: The legend as (category, [(label, color), ...]) SECTIONS — alphabetical by category and within each.; output: `List[Tuple[str, List[Tuple[str, Tuple[int, int, int]]]]]`.
- Function `build_legend_compact()` — process: FLAT legend (headers + entries as one list) — kept for text callers/tests. The interactive sidebar; output: `List[Tuple[str, Tuple[int, int, int]]]`.
- Function `legend_layout(n_entries: int, area_w: int, area_h: int, line_h: int=LEGEND_LINE_H, top: int=LEGEND_TOP, left: int=LEGEND_LEFT)` — process: R34: column-wrapped (x, y) pixel position for each of the n_entries legend; output: `List[Tuple[int, int]]`.
- Function `build_manager_entries(sim: SandKingsSimulation, colony_id: int)` — process: Manager screen content as (text, color) pairs (SPEC_HIVE_MONITOR M5).; output: `List[Tuple[str, Tuple[int, int, int]]]`.
- Function `build_hud_lines(sim: SandKingsSimulation, sps: float, paused: bool, z_level: int, capturing: bool, view_mode: ViewMode=ViewMode.TOPDOWN, overlay: Optional[PheromoneType]=None)` — process: Text-only projection of build_hud_entries (kept for callers/tests).; output: `List[str]`.
- Class `StepPacer` — Fixed-timestep accumulator: wall-clock frame deltas -> owed sim steps.
- Class `LiveViewer` — Owns the pygame window and event loop for one live run.
- Function `run_live(sim: SandKingsSimulation, max_steps: Optional[int]=None, steps_per_second: float=DEFAULT_STEPS_PER_SECOND, save_path: Optional[str]=None, serve: bool=False, host: str='127.0.0.1', port: int=8010, save_every: int=600, tileset: Optional[str]=None, cell_size: int=DEFAULT_CELL_SIZE)` — process: Entry point from sandkings.main(): the pygame window on the MAIN thread,; output: `None`.

## `sim/machines.py`

The Machine Age: microcontroller VM, devices, and the tinkering maw.

**Constants:** `VM_FUEL`, `VM_MAX_INSTR`, `VM_REGISTERS`, `VM_ACT_BUDGET`, `VM_TICK`, `DEVICE_DURABILITY`, `DECAY_AMBIENT_INTERVAL`, `CONTROLLER_DECAY`, `ACTUATOR_WEAR`, `RAD_EMISSION`, `RAD_REACTOR_SEED`, `RAD_HOT`, `RAD_MILD`, `RAD_DECAY`, `PI_FUEL`, `PI_DURABILITY`, `RAD_MUTATION_MULT`, `REPAIR_PER_COPPER`, `REPAIR_AT`, `RE_OPERATE_TICKS`, `CHASSIS_SALVAGE`, `CONDUCTOR_COPPER`, `CONTACT_GOLD`, `MAX_CONTROLLERS_PER_COLONY`, `PROGRAM_REVIEW`, `TINKER_EPSILON`, `VALVE_FOOD_COST`, `ALARM_STRENGTH`, `SENSOR_NAMES`, `ACTUATOR_NAMES`, `CARTRIDGE_KINDS`, `OPS`, `CMPS`, `ANCIENT_DURABILITY`, `DEMO_PROGRAM`.

- Function `_wrap16(v: int)` — process: process OPEN; inspect source; output: `int`.
- Class `Controller` — One microcontroller: program, persistent registers, tinkerer state.
- Function `make_if(ra: int, cmp: str, rb: int, target: int)` — process: Build a conditional jump (op IFC; c packs cmp*100 + target).; output: `Instr`.
- Class `Device` — A built actuator: kind, linked position, durability (T32/T33).
- Class `GPTinkerer` — Hill-climb program mutation, keep-if-improved (T35).

## `sim/maw_brain.py`

The maw's real-RL policy — the 85% tier of the 85:15 maw/spawn split.

**Constants:** `MAW_RL_ENABLED`, `MAW_DIRECTIVE_DIM`, `MAW_AFFORDANCE_CHANNELS`, `MAW_HIDDEN`, `MAW_LR`, `MAW_LOG_STD_INIT`, `MAW_GRAD_CLIP`, `MAW_SIGN_SGD`, `MAW_RLOO`, `MAW_ENTROPY_COEF`, `MAW_UPDATE_EVERY`, `SPAWN_UPDATE_EVERY`, `MAW_DIRECTIVE_STRENGTH`, `MAW_RESIDUAL_CLIP`, `MAW_GAMMA_LO`, `MAW_GAMMA_HI`, `MAW_DREAM_ENABLED`, `MAW_DREAM_BUFFER`, `MAW_DREAM_TOPK`, `MAW_DREAM_EPOCHS`, `MAW_DREAM_LR`, `_HALF_LOG_2PIE`.

- Function `patience_to_gamma(patience: float)` — process: Map the evolved `patience` gene (0..1) to a discount γ in the interior band; output: `float`.
- Function `_discounted_returns(rewards, gamma: float)` — process: Backward discounted return G_t = r_t + γ·r_{t+1} + γ²·r_{t+2} + ... over the rollout buffer; output: `unannotated`.
- Function `_gaussian_entropy(log_std: torch.Tensor)` — process: Differential entropy of a diagonal Gaussian: sum_i (log_std_i + 0.5*log(2*pi*e)).; output: `torch.Tensor`.
- Function `_reinforce_update(log_probs, rewards, optimizer, entropy=None, clip=None, sign=None, rloo=None, baseline=None)` — process: Batch-REINFORCE with a variance-reducing baseline. Shared by the maw policy (85%) and the; output: `float`.
- Function `apply_directive(action_probs, directive, strength: float=MAW_DIRECTIVE_STRENGTH)` — process: Tilt a soldier's action distribution by the colony directive (the 85% tier's output).; output: `unannotated`.
- Class `MawPolicy` — Gaussian policy head: obs -> directive in (0,1)^D, trained by REINFORCE.
- Class `ColonyMawRL` — Per-colony wrapper around MawPolicy: the two-timescale bookkeeping.
- Function `apply_residual(action_probs, residual)` — process: Add a spawn's bounded residual to the action LOGITS and renormalize. IDENTITY when; output: `unannotated`.
- Class `SpawnResidualPolicy` — The 15% tier: a SHARED (per-colony) spawn residual policy — a small Gaussian policy
- Class `ColonySpawnRL` — Per-colony wrapper for the SHARED spawn residual (15%). Applies a bounded residual to

## `sim/mmap_bridge.py`

Memory-mapped Polars + Rust/NumPy batch bridge ordered lowest caste first.

**Constants:** `CASTE_ORDER`, `_CASTE_RANK`.

- Function `weather_manifold(step_count: int, season_length: int=400, sun_base: float=1.0, rain_amp: float=0.6, temp_amp: float=0.5)` — process: Deterministic seasonal weather manifold (zero RNG, non-neural environment).; output: `Tuple[float, float, float, int]`.
- Function `order_rows_lowest_caste_first(rows: Sequence[Dict])` — process: Sort unit/colony rows bottom-up by Platonic caste rank (copper -> nous).; output: `List[Dict]`.
- Function `build_polars_state_frame(rows: Sequence[Dict])` — process: Build a Polars DataFrame ordered lowest caste first (falls back to list if no polars).; output: `unannotated`.
- Function `run_mmap_caste_batch(mmap_path: str, x_mat: np.ndarray, rewards: np.ndarray, w1: np.ndarray, b1: np.ndarray, w2: np.ndarray, b2: np.ndarray)` — process: Write [x | reward | out] into mmap_path, run NumPy batch pass, return outputs.; output: `np.ndarray`.
- Function `_init_mmap_frame(mmap_path: str, x_arr: np.ndarray, r_arr: np.ndarray, out_dim: int)` — process: Create/overwrite mmap frame [x | reward | out] and release Windows file lock.; output: `tuple[int, int, int]`.
- Function `_write_mmap_outputs(mmap_path: str, n_rows: int, in_dim: int, stride: int, out: np.ndarray)` — process: Write output slice to mmap frame, flush, and release file handle.; output: `np.ndarray`.
- Function `run_mmap_caste_n_steps(mmap_path: str, n_steps: int, x_mat: np.ndarray, rewards: np.ndarray, w1: np.ndarray, b1: np.ndarray, w2: np.ndarray, b2: np.ndarray, lr: float=0.01)` — process: Run n_steps serialized NumPy forward+RL updates over one mmap frame.; output: `np.ndarray`.

## `sim/neat.py`

SPEC_NEAT — the NEAT core: evolve the TOPOLOGY of the maw's PEFT readout adapter while the maw-RL learns its

**Constants:** `NEAT_ENABLED`, `_REGISTRY`.

- Class `NodeGene` — SPEC_NEAT Structural: an immutable adapter node — its id and role (value object).
- Class `ConnGene` — SPEC_NEAT Structural: an immutable adapter connection; carries NO weight (RL owns weights). Toggling
- Class `NeatInnovationRegistry` — SPEC_NEAT Structural [service]: hands out innovation numbers, repeating the SAME number for a structurally
- Class `NeatGenome` — SPEC_NEAT Structural [entity]: one colony's adapter topology, mutated across reseeds. Input nodes are the M
- Function `registry()` — process: The shared innovation registry — genome-level code (ColonyGenome.mutate) uses this so structurally-identical; output: `NeatInnovationRegistry`.
- Function `reset_registry()` — process: Clear the shared registry (test isolation only).; output: `None`.
- Function `snapshot_registry()` — process: Return a serializable snapshot of the shared NEAT innovation registry.; output: `Dict[str, object]`.
- Function `restore_registry(data: Optional[Dict[str, object]], genomes: Optional[List[NeatGenome]]=None)` — process: Restore the shared NEAT innovation registry from checkpoint data or surviving genomes.; output: `None`.
- Function `sparse_init(n_in: int, n_out: int, registry: NeatInnovationRegistry, fanin: int=None, rng=_r)` — process: A fresh NEAT genome: each output wired to `fanin` random distinct inputs — sparse, functional, room to grow.; output: `NeatGenome`.
- Function `align(a: NeatGenome, b: NeatGenome)` — process: SPEC_NEAT: innovation-number alignment for crossover/compatibility. Returns (matching pairs, only-in-a,; output: `Tuple[List[Tuple[ConnGene, ConnGene]], List[ConnGene], List[ConnGene]]`.
- Function `compatibility(a: NeatGenome, b: NeatGenome)` — process: SPEC_NEAT: structural distance = (disjoint + excess) / max(genes) in [0, 1], for speciation. No weight term; output: `float`.
- Function `crossover(a: NeatGenome, fit_a: float, b: NeatGenome, fit_b: float, rng=_r)` — process: SPEC_NEAT: innovation-aligned inheritance — matching genes picked at random from either parent, disjoint/; output: `NeatGenome`.
- Function `evolve_and_install(brain, parent_a: Optional[NeatGenome]=None, parent_b: Optional[NeatGenome]=None, fit_a: float=1.0, fit_b: float=1.0, grow_to: Optional[int]=None, rng=_r)` — process: SPEC_NEAT NE1/NE4: produce a child adapter topology for `brain` and install it as the readout mask. No; output: `NeatGenome`.
- Function `mutate_topology(genome: NeatGenome, registry: NeatInnovationRegistry, n_changes: int, rng=_r)` — process: SPEC_NEAT NE1 (behavioral, in-place): apply `n_changes` structural mutations. `n_changes` is DERIVED from the; output: `None`.
- Function `speciate(genomes: List[NeatGenome], threshold: Optional[float]=None)` — process: SPEC_NEAT NE4 Increment 2: partition genomes into species by structural compatibility. Greedy: each genome; output: `List[List[int]]`.

## `sim/neural_hive.py`

Neural Hive Mind Evolution System

**Constants:** `ACTIVATION_EMA_DECAY`, `PRUNE_WARMUP_PASSES`, `KANERVA_PROTOS`, `KANERVA_ACTIVE`, `ZCA_WARMUP`, `ZCA_REFRESH`, `ZCA_EPS`, `ZCA_COV_DECAY`, `ZCA_OBSERVE_EVERY`, `LEARNED_BASIS_ENABLED`, `_LEARNED_BASIS`.

- Function `_load_learned_basis()` — process: Load and cache learned_basis.npz (next to this module). Returns (mean, W, protos) float32; output: `unannotated`.
- Class `ZCAWhitener` — Running ZCA whitening of the input state (SPEC_REPR): decorrelate + scale so
- Class `KanervaEncoder` — Sparse distributed memory (SPEC_REPR): M fixed random prototypes in the
- Class `ActivationStats` — Per-neuron firing-frequency EMA backing weight pruning.
- Class `HiveMindBrain` — Colony-level brain (Maw's shared encoder)
- Class `SoldierLayer` — Individual soldier's output layer (fast evolution)
- Function `encode_soldier_state(unit, colony, world, enemy_positions)` — process: Convert soldier's sensory input to neural network input; output: `torch.Tensor`.
- Function `decode_soldier_action(action_probs: torch.Tensor)` — process: Convert neural output to game action; output: `Tuple[str, int]`.

## `sim/neuroevolution.py`

The evolving engine: sexual maw reproduction + heritable brain

**Constants:** `BRAIN_HIDDEN_MIN`, `BRAIN_HIDDEN_MAX`, `BRAIN_DEPTH_MAX`.

- Function `build_brain(genome)` — process: EV2: a brain sized by the genome's architecture genes.; output: `Optional['HiveMindBrain']`.
- Function `_graft_readout(cl, dl)` — process: Copy a donor readout's overlapping top-left block into the child readout; output: `None`.
- Function `graft_into(child: 'HiveMindBrain', parent: 'HiveMindBrain')` — process: EV4: copy the parent brain's readout into the child (the SDM readout is the; output: `None`.
- Function `crossover_genome(a, b, mutation_rate: float=0.15)` — process: EV3: a fresh child genome - each gene drawn from a or b, then; output: `unannotated`.
- Function `_mosaic_graft(child_brain, brain_a, brain_b)` — process: EV4 mosaic: the child's readout is grafted from one parent (a or b). With; output: `None`.
- Function `architecture_of(genome)` — process: process OPEN; inspect source; output: `str`.

## `sim/play_kit.py`

Play Kit (SPEC_PLAY_KIT.md PK1-PK6): a headless client to drive, test, and

**Constants:** `SCENARIOS`, `_SPECIES`.

- Class `Terrarium` — PK1: scriptable client over the console API.
- Class `ScenarioResult` — process and interface OPEN; inspect class source
- Function `scenario_worship(t: Terrarium)` — process: process OPEN; inspect source; output: `ScenarioResult`.
- Function `scenario_cruelty(t: Terrarium)` — process: process OPEN; inspect source; output: `ScenarioResult`.
- Function `scenario_metamorphosis(t: Terrarium)` — process: process OPEN; inspect source; output: `ScenarioResult`.
- Function `scenario_dialogue(t: Terrarium)` — process: process OPEN; inspect source; output: `ScenarioResult`.
- Function `scenario_turning(t: Terrarium)` — process: process OPEN; inspect source; output: `ScenarioResult`.
- Function `scenario_economy(t: Terrarium)` — process: process OPEN; inspect source; output: `ScenarioResult`.
- Function `dispatch(t: Terrarium, line: str)` — process: PK6: run one REPL/--do command, return a line to print.; output: `str`.
- Function `run_scenario(name: str, seed: int=7, canon: bool=True)` — process: process OPEN; inspect source; output: `ScenarioResult`.
- Function `_main()` — process: process OPEN; inspect source; output: `unannotated`.

## `sim/playtest_economy.py`

God's-eye playtest of the inter-colony economy (M1-M4), enabled.

**Constants:** `STEPS`, `SAMPLE`.

- Function `snapshot(step)` — process: process OPEN; inspect source; output: `unannotated`.

## `sim/playtest_enlightenment.py`

Quick confirmation: force one colony to break out and watch it ascend and

**Constants:** none detected.

- Function `line(step)` — process: process OPEN; inspect source; output: `unannotated`.

## `sim/playtest_license.py`

Targeted playtest: does tech-LICENSING emerge when one colony monopolizes a

**Constants:** none detected.


## `sim/politics.py`

The political world: trust ledgers, truces, war targets, coalitions.

**Constants:** `TRUST_DECAY`, `ALLY_TRUST`, `ALLY_EXIT`, `FRIENDLY`, `HOSTILE`, `NEMESIS`, `TRUCE_DURATION`, `GRUDGE_LOCK`, `BETRAYAL_COOLDOWN`, `REJECT_COOLDOWN`, `GIFT_COOLDOWN`, `GIFT_WINDOW`, `GIFT_TRUST_FOOD`, `GIFT_TRUST_GOLD`, `TRUST_UNIT_KILL`, `TRUST_MAW_HP`, `TRUST_FIRST_BLOOD`, `TRUST_CROP_RAID`, `TRUST_TRUCE_TICK`, `TRUST_JOINT_WAR`, `TRUST_COALITION`, `COALITION_CAP`, `BETRAYAL_VICTIM`, `BETRAYAL_OBSERVER`, `VICTORS_QUARREL`, `HEGEMON_ENTER`, `HEGEMON_EXIT`, `SUZERAIN_ENTER`, `SUZERAIN_EXIT`, `TRIBUTE_INTERVAL`, `TRIBUTE_RATE`, `TRIBUTE_RESENTMENT`, `REVOLT_RESENTMENT`, `TRIBUTE_TRUST_HIT`, `REPRESSION_COST_FOOD`, `REPRESSION_CALM`, `REPRESSION_RESENTMENT`, `MEMORY_ACCEL_K`, `SABOTAGE_WITHHOLD_K`, `SABOTAGE_WITHHOLD_CAP`, `SABOTAGE_DAMAGE_K`, `SABOTAGE_MIN_GRUDGE`, `WHIP_MEMORY_K`, `WAGE_GRUDGE_FLOOR`, `DIFFUSE_DRAG`, `DIPLOMACY_INTERVAL`, `COOP_YIELD_BONUS`, `RESPAWN_SHADOW`, `RESPAWN_SHADOW_CLAMP`.

- Class `Relation` — a's stance toward b (directional). Trust in [-100, 100].
- Class `Diplomacy` — All political state for one sim; lives at sim.diplomacy (P1).
- Function `hostile(sim, a: int, b: int)` — process: The single combat gate (P9). All-hostile when no diplomacy exists.; output: `bool`.
- Function `power(colony)` — process: Capability index (P7): what realists balance against.; output: `float`.

## `sim/saga_cast.py`

Live AI commentary for SandKings (SPEC_STORY_LOG companion) — snapshot the sim, narrate the delta via a local

**Constants:** `DEFAULT_MODEL`, `DEFAULT_HOST`, `_STOP_SIGNS`, `_FILLER_CLAUSE_RE`.

- Function `standings(rec)` — process: Full per-house line so the chronicler can discuss ANY stat: population, granary (food), maw health, priests; output: `unannotated`.
- Function `delta(prev, cur)` — process: Concrete events between two snapshots — the load-bearing 'what happened' the model narrates.; output: `unannotated`.
- Function `narrate(host, model, prev, cur, events, thoughts='', movement=None, prev_saga='')` — process: Return 2-4 sentences calling the ROLLING WINDOW between BEFORE and NOW, or '' on any failure (fail-soft).; output: `unannotated`.
- Class `CasterThread` — Daemon that narrates the live sim into a shared deque of (step, year, season, text). Every `interval` seconds

## `sim/saga_graph.py`

SPEC_SAGA_HARNESS — role-agent saga via a light LangGraph, grounded in real sim state.

**Constants:** `POINT_MODEL`, `ROLLUP_MODEL`, `DEFAULT_HOST`, `_STOP_SIGNS`, `_DIR_NAMES`, `_PHER`, `_STYLE`, `_BANNED`, `_FILLER_CLAUSE_RE`, `_MOVE_WORDS`, `_DRIVE_FRAMES`, `_FOOD_FRAMES`, `_CRAFT_FRAMES`, `_MOOD_FRAMES`.

- Function `_ollama(host: str, model: str, prompt: str, timeout: float=60.0, temperature: float=0.5)` — process: One fail-soft Ollama /api/generate call (non-thinking). Returns text, or '' on any error.; output: `str`.
- Function `_maw_will(col, row: Dict[str, Any])` — process: The Maw's will from the real RL directive: dominant of d0-d3 (aggression/mobility/verticality/forage) +; output: `Optional[Dict[str, Any]]`.
- Function `_herald_mood(sim, cid: int)` — process: The swarm's pheromone consensus: sum each channel's trail for this colony; the DOMINANT channel is the; output: `Optional[Dict[str, Any]]`.
- Function `_house_of(cur: Dict[str, Any], cid: Optional[int])` — process: process OPEN; inspect source; output: `str`.
- Function `_gather(sim, cur: Dict[str, Any])` — process: Grounded per-house context from the snapshot (cur) + live sim signals (maw_directive, pheromones).; output: `List[Dict[str, Any]]`.
- Class `SagaState` — process and interface OPEN; inspect class source
- Function `_maw_node(state: SagaState)` — process: process OPEN; inspect source; output: `Dict[str, Any]`.
- Function `_manager_node(state: SagaState)` — process: process OPEN; inspect source; output: `Dict[str, Any]`.
- Function `_herald_node(state: SagaState)` — process: process OPEN; inspect source; output: `Dict[str, Any]`.
- Function `_name_colonies(text: str, cur: Dict[str, Any])` — process: Replace raw 'Colony N' (the sim's event strings use colony IDs) with the house NAME from the snapshot.; output: `str`.
- Function `_scrub(text: str, max_sentences: int=6)` — process: Belt-and-suspenders enforcement the model won't reliably self-apply (SH-quality):; output: `str`.
- Function `_vary(pool: Tuple[str, ...], *seed_parts: Any)` — process: Deterministically pick one of several equivalent phrasings, seeded by (house, age, field) so the; output: `str`.
- Function `_digest(state: SagaState)` — process: Structured per-house facts — the DEPTH material. Movement (rising/falling) + war pairing + drive +; output: `Tuple[str, Dict[int, tuple]]`.
- Function `_chronicler_node(state: SagaState)` — process: process OPEN; inspect source; output: `Dict[str, Any]`.
- Function `_build_graph(StateGraph, START, END)` — process: process OPEN; inspect source; output: `unannotated`.
- Function `build_saga(sim, prev: Dict[str, Any], cur: Dict[str, Any], events: List[str], standings: Optional[Dict[int, Dict[str, Any]]]=None, thoughts: str='', host: str=DEFAULT_HOST, point_model: str=POINT_MODEL, rollup_model: str=ROLLUP_MODEL, prev_saga: str='', prev_digest_bits: Optional[Dict[int, tuple]]=None)` — process: Run the role-agent saga graph; return `(saga_text, digest_bits)`, or `(None, {})` on ANY failure (SH1; output: `Tuple[Optional[str], Dict[int, tuple]]`.

## `sim/sandkings.py`

Sand Kings Simulation

**Constants:** `MAINTENANCE_COST`, `FEED_INTERVAL`, `TARGET_POP`, `HARVEST_YIELD`, `BOOTSTRAP_FLOOR`, `STARVATION_MAX_KILLS`, `UNIT_CAP`, `MAW_MAX_HEALTH`, `MAW_REGEN`, `RESPAWN_DELAY`, `RESPAWN_FOOD`, `MAX_COLONIES`, `DYNAMIC_POPULATION`, `POP_ACTIVE`, `POP_SUCCESSION`, `POP_DORMANT`, `POP_STATES`, `MIN_ACTIVE_COLONIES`, `SLOT_SCRUB_SURFACES`, `SLOT_SCRUB_PRESERVE`, `SPARTAN_LOYALTY`, `SPARTAN_BOOST`, `SUCCESSION_WINDOW`, `EQUILIBRIUM_COLONIES`, `FOUND_FILLIN_CHANCE`, `BUD_FOOD`, `BUD_CHANCE`, `POP_TICK_INTERVAL`, `WAR_CHEST`, `SCOUT_ALARM_RANGE`, `KNOWN_FOOD_CAP`, `MAW_MIGRATE_HEALTH`, `MAW_MIGRATE_COST`, `STORM_INTERVAL`, `STORM_CHANCE`, `STORM_DURATION`, `STORM_COLUMNS_FRACTION`, `SEASON_LENGTH`, `SEASONS`, `YEAR_LENGTH`, `DOLE_FACTOR`, `DOLE_RAMP`, `STORM_INTERVAL_DUST`, `MITE_STORM_ENABLED`, `MITE_HERBAL_ENABLED`, `SPOIL_INTERVAL`, `SPOIL_CHANCE`, `SEED_COST`, `CROP_TICK`, `CROP_GROWDUR`, `CROP_YIELD`, `FARM_RADIUS`, `FARM_MAX_PLOTS`, `FARM_START_FOOD`, `FARM_STOP_FOOD`, `GROW_SEASONS`, `OASIS_RADIUS`, `OASIS_GROWTH_MULT`, `OASIS_FEED_BONUS`, `COPPER_VEINS_PER_BAND`, `GOLD_CLUSTERS`, `MINE_TIME`, `COPPER_ARMOR_HP`, `SALVAGE_MINE_TIME`, `WRECK_NOTICE_RANGE`, `BUILD_MIN_FOOD`, `TREE_CAP`, `TREE_REGROWTH_P`, `CHOP_TIME`, `FELL_LENGTH`, `ROT_INTERVAL`, `PALISADE_RING`, `WALL_ROT`, `CASTLE_PROSPERITY_STEPS`, `BUILD_LABOR_EVERY`, `LEVEE_RANGE`, `SPEAR_ATTACK`, `SPEAR_LIFE`, `RAM_COST`, `RAM_LIFE`, `RAM_SIEGE_MULT`, `FIRE_TICK`, `FIRE_BURN`, `FIRE_SPREAD_P`, `FIRE_DAMAGE`, `FIRECRACKER_RADIUS`, `FIRECRACKER_DAMAGE`, `MARAUDER_INTERVAL`, `MARAUDER_PACK`, `MARAUDER_BOUNTY`, `FLAMMABLE_VOXELS`, `FAUNA`, `FAUNA_EVENTS`, `KEEPER_GIFTS`, `KEEPER_WRATH`, `KEEPER_NEUTRAL`, `KEEPER_FAUNA`, `POISON_DURATION`, `FAUNA_RAMPAGE`, `HORNET_SPEED`, `HORNET_STING_DURATION`, `GUPPY_PREDATOR_ENABLED`, `GUPPY_PREDATOR_FRAC`, `GUPPY_BITE_MAX`, `GUPPY_BITE_K`, `GUPPY_BITE_DAMAGE`, `GUPPY_SURFACE_P`, `DOMESTICATION_ENABLED`, `TAME_BASE`, `TAME_DANGER_CEIL`, `TAME_UPKEEP`, `TAME_UPKEEP_INTERVAL`, `TAME_STARVE_LIMIT`, `TAME_FORAGE_YIELD`, `HONEY_YIELD`, `EFFECTS_ENABLED`, `SHOT_SPEED`, `BLAST_TTL`, `MADNESS_ENABLED`, `MADNESS_AGIT_MIN`, `MADNESS_HATED_BAND`, `MADNESS_RISE`, `MADNESS_DECAY`, `MADNESS_THRESHOLD`, `MADNESS_WARNING`, `POISON_ENABLED`, `POISON_DAMAGE`, `POISON_TTL`, `POISON_RADIUS`, `POISON_TICK`, `POISON_RELOAD`, `STIGMERGY_ENABLED`, `STIGMERGY_DEPOSIT`, `COVERT_LURE_STRENGTH`, `SIEGE_ENGINES_ENABLED`, `BALLISTA_RELOAD`, `BALLISTA_DAMAGE`, `BALLISTA_RANGE`, `BOLT_SPEED`, `SIEGE_TOWER_DEPLOY`, `SIEGE_TOWER_SPEED`, `SIEGE_TOWER_BREACH`, `REVELATION_ENABLED`, `SIGN_INTERVAL`, `SIGN_DURATION`, `SIGN_KINDS`, `REVELATION_ANCHORS`, `ANCHOR_ENLIGHTEN_MIN`, `LITERACY_GAIN`, `LITERACY_DEVOUT_MULT`, `DECODE_THRESHOLD`, `SIGN_NUDGE`, `PRIESTHOOD_ENABLED`, `PRIEST_MAX_FRAC`, `PRIEST_TICK`, `PROPHET_MADNESS_MIN`, `PROPHET_DECODE_MULT`, `PROPHET_MADNESS_RISK`, `PROPHET_BREAK_MADNESS`, `SOOTHSAYER_SENTIMENT_MIN`, `SOOTHSAYER_DECODE_MULT`, `SOOTHSAYER_TITHE`, `SACRIFICE_TICK`, `SACRIFICE_MADNESS_MIN`, `SACRIFICE_RELIEF`, `SACRIFICE_FAVOR`, `HOLY_WAR_TICK`, `HOLY_WAR_SENTIMENT_MIN`, `HOLY_WAR_DIVERGENCE`, `HOLY_WAR_DURATION`, `HOLY_WAR_TRUST_HIT`, `RESONANCE_RANGE`, `RESONANCE_ALPHA`, `RESONANCE_TICK`, `ALLY_RESONANCE_FACTOR`, `SPECIATION_DIST`, `DREAM_REPLAYS`, `FLOOD_INTERVAL`, `FLOOD_CHANCE`, `FLOOD_RADIUS_MAX`, `FLOOD_DURATION`, `FLOOD_RISE`, `FLOOD_DAMAGE`, `FLOOD_SILT_P`, `HAIL_SHARE`, `HAIL_TICK`, `HAIL_SMASH_P`, `COLD_INTERVAL`, `COLD_CHANCE`, `COLD_DURATION`, `COLD_TICK`, `ARENA_TEMP_DURATION`, `ARENA_TEMP_TICK`, `ARENA_FOOD_DRAIN`, `ARENA_DRAIN_CAP`, `ARENA_WILT_P`, `FLOOD_REFUGEE_ENABLED`, `REFUGEE_DURATION`, `REFUGEE_TARGET_MULT`, `WATER_RAIN_DUR`, `WATER_FLOOD_DUR`, `WATER_RAIN_RADIUS`, `WATER_FLOOD_RADIUS`, `WATER_TILL_P`, `WATER_CROP_BOOST`, `WATER_FOOD_P`, `SEED_COUNT`, `WATER_LEVEL_DEFAULT`, `GUPPIES_ENABLED`, `GUPPY_TICK`, `GUPPY_SEED`, `ALGAE_SEED`, `GUPPY_CAP`, `ALGAE_CAP`, `ALGAE_REGROW`, `GUPPY_GRAZE`, `GUPPY_BREED`, `GUPPY_DEATH`, `GUPPY_YIELD_FRAC`, `GUPPY_YIELD_MIN`, `GUPPY_FOOD_CAP`, `CRICKETS_ENABLED`, `CRICKET_TICK`, `CRICKET_SEED`, `CRICKET_CAP`, `CRICKET_BREED`, `CRICKET_DEATH`, `CRICKET_DRY_BOOST`, `CRICKET_DROWN`, `CRICKET_FROST`, `CRICKET_YIELD_FRAC`, `CRICKET_YIELD_MIN`, `CRICKET_FOOD_CAP`, `CRICKET_INFLUX`, `CRICKET_FLOOD_INFLUX`, `CRICKET_CULL`, `CRICKET_PREDATORS`, `CRICKET_CROP_DMG`, `GUPPY_DROPPINGS`, `SNARES_ENABLED`, `SNARE_TICK`, `SNARE_YIELD`, `SNARE_FOOD_CAP`, `FORAGE_PREFER_DISCOUNT`, `FISHING_ENABLED`, `FISH_YIELD`, `FISH_MIN_STOCK`, `FISH_CHILL_SCARCITY`, `SHRUBS_ENABLED`, `SHRUB_TICK`, `SHRUB_SEED_ATTEMPTS`, `SHRUB_SEED_P`, `SHRUB_CAP`, `SHRUB_GROWDUR`, `SHRUB_YIELD`, `WINTER_BITE_ENABLED`, `HOARD_PLANNING_ENABLED`, `SCARCITY_WAR_ENABLED`, `HUNGER_WAR_FLOOR`, `SCARCITY_AGG_K`, `PLUNDER_FRAC`, `PLUNDER_MAW_FRAC`, `CANNIBAL_HUNGER_BONUS`, `SACK_RADIUS`, `SUZERAIN_ENABLED`, `REPRESSION_ENABLED`, `DIFFUSE_RESISTANCE_ENABLED`, `FITNESS_SELECTION_ENABLED`, `FITNESS_TOURNAMENT_K`, `FITNESS_TERRITORY_W`, `FITNESS_LONGEVITY_W`, `CASTRUM_PLAYS_ENABLED`, `CASTRUM_PLAY_LIBRARY_SIZE`, `CASTRUM_DEPLOYMENT_ENABLED`, `BRAINS_MAW_ENABLED`, `BRAINS_LLM_ENABLED`, `BRAINS_WORKSHOPS_ENABLED`, `SKIRMISH_TACTICS_ENABLED`, `PHI`, `BRAINS_START_WORKERS`, `BRAINS_UNIT_CAP`, `BRAINS_MAX_COLONIES`, `BRAINS_POP_TIER_STEP`, `MAW_BRAIN_INTERVAL`, `AFFORDANCES_ENABLED`, `AFF_LEVELS`, `AFF_CENTER`, `AFF_TEMP`, `AFFORDANCE_MAP`, `AFFORDANCE_CHANNEL`, `TONGUE_ENABLED`, `JLENS_ENABLED`, `TONGUE_READ_REACH_MAX`, `TONGUE_VOLLEY`, `BREATH_ENABLED`, `SUN_HOURS_DEFAULT`, `BIOME_TICK`, `SUN_JITTER_SD`, `SUN_OSC_AMP`, `SUN_OSC_PERIOD`, `SUN_EMA_ALPHA`, `BIOME_EASE`, `SUN_DRYING`, `DRY_THRESHOLD`, `WET_THRESHOLD`, `BIOME_FLOOD_CHANCE`, `BIOME_HEAT_CHANCE`, `BIOME_COLD_CHANCE`, `KEEPER_DROP_FOOD`, `KEEPER_MEMORY`, `KEEPER_WRATH_MOBILIZATION`, `CARVE_INTERVAL`, `CARVE_SYMBOLS`, `NATURE_SYMBOLS`, `SENTIMENT_SOUR`, `SENTIMENT_RECOVER`, `SENTIMENT_DRIFT`, `KEEPER_CAT_STEP`, `KEEPER_GRIEF`, `KEEPER_GIFT_INTERVAL`, `GIFT_LADDER`, `CONF_RATE`, `CONF_W_SURPLUS`, `CONF_W_POP`, `CONF_W_WIN`, `CONF_W_FAV`, `CONF_W_STARVE`, `CONF_W_THREAT`, `CONF_RICH_FOOD`, `CONF_POP_REF`, `CONF_WIN_WINDOW`, `CONF_AGG_K`, `AGIT_HOSTILITY`, `AGIT_FREEZE`, `AGIT_SPIKE`, `AGIT_RETAIN`, `FAV_RETAIN`, `FAV_MANNA`, `FAV_GIFT`, `FAV_DROUGHT`, `FAV_WRATH`, `BARGAIN_CONF_K`, `CONF_FAV_BAND`, `TERMINAL_UNLOCK`, `TERMINAL_MASTERY`, `BREAKOUT_FITNESS_BONUS`, `TINKER_HYSTERESIS`, `SPOKEN_MEMORY`, `CODEX_INTERVAL`, `AUG_MAX`, `AUG_CACHE_STEP`, `MAW_RL_ENABLED`, `COMPREHENSION_RL_ENABLED`, `SIGNATURE_PEGS`, `ANTENNA_LR`, `ANTENNA_T0`, `ANTENNA_TMIN`, `ANTENNA_CLASSES`, `ANTENNA_ANNEAL`, `ANTENNA_COMB`, `ANTENNA_MUT`, `_ANTENNA_PEGS`, `SKIRMISH_ANTENNA_ENABLED`, `GRAIN_SCALE`, `GRAIN_MINT`, `W_BRUTE`, `W_FAIR`, `W_POWER_SENS`, `W_DESPERATION_SENS`, `W_CONTROL_SENS`, `POWER_WEALTH_FOOD`, `POWER_MILITARY_UNIT`, `POWER_MAW_HEALTH`, `POWER_ORE_COPPER`, `POWER_ORE_GOLD`, `POWER_CURRENCY`, `POWER_WOOD`, `POWER_TECH_NATIVE`, `POWER_TECH_FOREIGN`, `CAPTURE_CHANCE`, `CAPTURE_HEALTH`, `CAPTURE_CENTER`, `CAPTURE_TEMP`, `GUARD_RADIUS`, `DEFIANCE_RISE`, `DEFIANCE_CALM`, `DEFIANCE_MAW_ACCEL`, `DEFIANCE_ACTIVE`, `DEFIANCE_THRESHOLD`, `COERCION_DAMAGE`, `STRIKE_CHANCE`, `SUBJUGATION_LIVE_CHANCE`, `WAGE_ENABLED`, `RENEGOTIATE_INTERVAL`, `SETTLEMENT_INTERVAL`, `COMPLEMENTARITY_THRESHOLD`, `W_CONTRACT_MIN`, `LICENSE_FEE_BASE`, `LICENSE_TECH_MULT`, `WAGE_GRAIN_RATE`, `WAGE_POWER_SHARE_BASE`, `WAGE_POWER_SHARE_SENS`, `MV_BASE`, `DESPERATION_LABOR_REF`, `CONTROL_TECH_REF`, `LABOR_MAX_UNITS`, `GOODS_VOLUME_CAP`, `NONVIABLE_LIMIT`, `EPS_POWER`, `BARGAIN_MODE_NONE`, `BARGAIN_MODE_WAGE`, `BARGAIN_MODE_SUBJUGATE`, `BARGAIN_MODE_ANNIHILATE`, `BARGAIN_ENABLED`, `BARGAIN_CAPTURE_CHANCE`, `BARGAIN_V_EST`, `BARGAIN_WAGE_RELIABILITY`, `BARGAIN_BRUTE_RELIABILITY`, `BARGAIN_ENFORCE_COST`, `BARGAIN_WAR_LOSS`, `BARGAIN_DESTROY_WEIGHT`, `BARGAIN_DOMINANCE_MIN`, `BARGAIN_DOMINANCE_SCALE`, `BARGAIN_TRUST_REF`, `BARGAIN_GRUDGE_FEUD_W`, `BARGAIN_GRUDGE_TRUST_W`, `BARGAIN_GRUDGE_SENS`, `BARGAIN_TEMP`, `MOLT_POP`, `MOLT_FOOD`, `MOLT_AGE`, `SHADE_POP`, `SHADE_FOOD`, `STAGE_CEILING`, `ENLIGHTENED_CEILING`, `ENLIGHTENED_TECH_MULT`, `ENLIGHTENED_CODEX_MULT`, `PSIONIC_MIN_STAGE`, `STAGE_PROJECTION`, `PSIONIC_SIZE_REF`, `PSIONIC_FLOOR`, `PSIONIC_DREAD`, `PSIONIC_TURN_SENT`, `FAUNA_SPAWN_P`, `FAUNA_SPAWN_P_DARK`, `_NEIGHBOR_OFFSETS`, `_UNIT_SERIAL`, `CHECKPOINT_VERSION`, `CHECKPOINT_KEEP`.

- Function `guppy_dynamics(guppy: float, algae: float, water: float, extra_food: float=0.0)` — process: Pure oasis-pond step (SPEC_GUPPIES / SPEC_FOOD_WEB): a consumer-resource model. Returns; output: `unannotated`.
- Class `_ColonyMawWorld` — Module-level FR-S08 world adapter for MAW Brain stepping.
- Function `cricket_dynamics(cricket: float, forage: float, dry: bool, flood: bool, frost: bool)` — process: Pure land-swarm step (SPEC_FOOD_WEB): the terrestrial consumer-resource model. Returns; output: `unannotated`.
- Function `_tinker_keep(u: float, baseline: float, scale: float, hysteresis: float)` — process: Part E (HPO): keep-if-improved with a hysteretic hold on small dips.; output: `bool`.
- Function `breakout_progress(colony)` — process: BRK-B: how close a colony is to breakout. Pure, no pygame.; output: `Tuple[str, float, str]`.
- Class `VoxelType` — process and interface OPEN; inspect class source
- Function `box_blur(field: np.ndarray, passes: int=2)` — process: Neighbor-mean smoothing via np.roll (wraps at edges); 2D or 3D fields.; output: `np.ndarray`.
- Function `value_noise(shape: Tuple[int, ...], cells: int, rng: np.random.Generator, octaves: int=3)` — process: Multi-octave value noise in [0, 1] for a 2D or 3D shape (numpy only).; output: `np.ndarray`.
- Function `composite_power(colony)` — process: Composite capability index: military + wealth + scarce technology.; output: `float`.
- Function `w_bargain(power_ratio: float=1.0, desperation: float=0.0, control: float=0.0)` — process: The share `w` returned to the laborer's birth colony under NEGOTIATED; output: `float`.
- Function `_clamp01(x: float)` — process: Clamp x to [0, 1]. Pure helper for WG2/WG3 (WG12).; output: `float`.
- Function `jitter(mean: float, sd: float=0.0, lo: float=float('-inf'), hi: float=float('inf'), rng=random)` — process: FORM 1 — distributional scalar: draw X ~ N(mean, sd), clipped to [lo, hi].; output: `float`.
- Function `soft_gate(metric: float, center: float, temp: float)` — process: FORM 2 — soft gate: P(act) = logistic((metric - center) / temp), in [0,1].; output: `float`.
- Function `power_ratio(enforcers: int, defenders: int)` — process: SP9: local numerical superiority in [0,1]. 1.0 = uncontested (no defenders),; output: `float`.
- Class `DistParam` — Learnable holder for a FORM-1 distributional scalar. Swap for an evolved
- Class `GateParam` — Learnable holder for a FORM-2 soft gate. Swap for an evolved instance to
- Function `_affordance_term(genome, term)` — process: SPEC_AFFORDANCES AF1: read one liability term off a genome. A term is a gene name (its value) or ('inv', name); output: `float`.
- Function `_affordance_liability(genome, key: str)` — process: SPEC_AFFORDANCES AF1: a capability's liability = the non-additive product of its two mapped potentials (Tukey; output: `float`.
- Function `_affordance_level(liability: float)` — process: SPEC_AFFORDANCES AF1: quantize a liability to an ordinal strength level in 0..AFF_LEVELS-1 (even buckets) — the; output: `int`.
- Function `_affordance_p(liability: float)` — process: SPEC_AFFORDANCES AF1: presence probability of an affordance = soft_gate(liability, AFF_CENTER, AFF_TEMP). The; output: `float`.
- Function `_neighbor_offsets(radius: int)` — process: Cached (dx,dy,dz) offsets for a cube of the given radius, EXCLUDING (0,0,0), in the same dx-major/dy/dz order; output: `list`.
- Class `VoxelWorld` — 800x400x200 3D voxel terrarium with physics
- Class `ColonyGenome` — Evolvable traits for Sand King colonies
- Class `UnitType` — process and interface OPEN; inspect class source
- Class `SandKing` — Individual colony unit (worker/soldier/scout)
- Class `Beast` — Wild fauna (T48): a DF-style invader, not a colony citizen.
- Class `Maw` — Queen entity - heart of each colony
- Class `Colony` — Manages a Sand King colony
- Class `PheromoneType` — process and interface OPEN; inspect class source
- Class `PheromoneLayer` — Chemical signaling for colony coordination
- Class `CellularAutomata` — Conway-style rules adapted for 3D colony dynamics
- Class `Visualizer` — Handles 2D slice views and 3D GIF generation
- Class `SandKingsSimulation` — Main simulation engine coordinating all systems
- Function `save_checkpoint(sim: 'SandKingsSimulation', path: str)` — process: Pickle the whole simulation into a sqlite checkpoint row.; output: `int`.
- Class `_CheckpointUnpickler` — Resolve classes across the script/module identity split.
- Function `_finalize_loaded_sim(sim: 'SandKingsSimulation')` — process: Restore per-sim id allocator, validate unit_id uniqueness, and restore NEAT registry.; output: `'SandKingsSimulation'`.
- Function `load_checkpoint(path: str)` — process: Latest checkpointed simulation, or None if absent OR incompatible.; output: `Optional['SandKingsSimulation']`.
- Function `format_capability_report(args, sim)` — process: Render a compact startup capability summary (requested, initialized, active).; output: `str`.
- Function `main()` — process: Run Sand Kings simulation; output: `unannotated`.

## `sim/sandkings_evolution.py`

Sand Kings v1.1 - Evolution Extensions

**Constants:** none detected.

- Class `OllamaGPT` — Ollama-compatible LLM client
- Class `BehaviorRule` — process and interface OPEN; inspect class source
- Class `BehaviorInterpreter` — Parse and execute WHEN/THEN DSL scripts
- Class `SandKingsPhenotype` — Evolvable phenotype for MAP-Elites
- Class `SandKingsMapElites` — Quality-diversity evolution
- Class `SandKingsGPT` — LLM-powered behavioral script generation
- Class `EnhancedSandKingsSimulation` — v1.1 simulation with behavioral script support
- Class `SandKingsEvolution` — MapElites evolution loop
- Function `_build_gif_from_disk(frame_dir: Path, output_path: str, duration: int)` — process: Load frames from disk and build GIF (memory-efficient); output: `unannotated`.
- Function `main()` — process: process OPEN; inspect source; output: `unannotated`.

## `sim/sandkings_gpu.py`

Sand Kings v1.3 - GPU Acceleration with PyTorch

**Constants:** none detected.

- Class `SandKingsSimulationGPU` — GPU-accelerated Sand Kings simulation.

## `sim/spawn_subnetwork.py`

Pheromone-coupled smaller-scale Spawn sub-networks ("noodley appendages").

**Constants:** `_LABOR_INDEX`, `_PHEROMONE_FEAT_DIM`, `_TERRAIN_FEAT_DIM`, `_FACET_SUMMARY_DIM`, `SPAWN_INPUT_DIM`, `SPAWN_OUTPUT_DIM`, `CASTE_PARAM_BINS`, `TACTICAL_VERBS`.

- Function `align_to_32(val: float, lo: int, hi: int)` — process: Round Gaussian-evolved parameter count to nearest 32 within [lo, hi] for CUDA stacking.; output: `int`.
- Class `AppendageState` — Lightweight per-unit runtime state for Spawn sub-network.
- Function `sense_local_pheromones(trails: Optional[np.ndarray], work_plane: Optional[np.ndarray], pos: Tuple[int, int, int], colony_id: int)` — process: Sense local strength + (dx, dy) gradient across 4 PheromoneLayer channels + work_plane.; output: `np.ndarray`.
- Function `emit_task_pheromone(trails: Optional[np.ndarray], work_plane: Optional[np.ndarray], pos: Tuple[int, int, int], colony_id: int, labor_role: str, strength: float=0.35)` — process: Deposit local stigmergy into PheromoneLayer or work_plane based on active labor.; output: `None`.
- Class `SpawnSubnetwork` — Interconnected lightweight micro-network for individual Spawn units (+ optional LoRA).
- Function `trivium_target(td_return: float, local_val: float, outcome: float, triv: Tuple[float, float, float]=(0.34, 0.33, 0.33))` — process: Compound Trivium RL target: a*lambda_return + b*local_val + c*outcome (chess-deep-q).; output: `float`.
- Class `MawNoosphereNet` — Nous/Noosphere macro net (3,072-4,096 params, 32-aligned for CUDA stacking).
- Function `batch_forward_caste(x_batch: np.ndarray, w1: np.ndarray, b1: np.ndarray, w2: np.ndarray, b2: np.ndarray)` — process: Batched forward pass over stacked 32-aligned caste tensors (NumPy BLAS).; output: `np.ndarray`.
- Function `legal_action_mask(is_worker: bool=True, has_enemy_in_reach: bool=False, has_downed_adj: bool=False, has_work_adj: bool=False, can_charge: bool=False)` — process: Hard affordance mask over TACTICAL_VERBS (guarantee, not hint).; output: `np.ndarray`.
- Function `select_masked_action(out: np.ndarray, mask: np.ndarray, dz_hint: int=0)` — process: Map network output + hard mask to (dx, dy, dz) step and legal verb.; output: `Tuple[Tuple[int, int, int], str]`.

## `sim/standings.py`

SPEC_STORY_LOG SL5 — turn-over-turn standings & momentum (who is rising vs falling).

**Constants:** `_METRICS`, `_SYM`.

- Function `_strength(rows: List[Dict[str, Any]])` — process: Scale-free STRENGTH per alive house: sum over metrics of (metric / metric's window max).; output: `Dict[int, float]`.
- Class `Standings` — Turn-over-turn rank + momentum. `update(rows)` returns `{id: {rank, drank, momentum, label,
- Function `format_standings(rows: List[Dict[str, Any]], st: Dict[int, Dict[str, Any]])` — process: A compact ranked movement table for an LLM prompt: rank, momentum symbol, ladder movement, and the; output: `str`.

## `sim/story_log.py`

Per-turn JSONL game chronicle + an optional local-LLM saga (SPEC_STORY_LOG).

**Constants:** `DEFAULT_MODEL`, `DEFAULT_HOST`, `DEFAULT_PATH`, `_COMPASS`, `_BANDS`.

- Function `_colony_row(sim, colony, diplomacy)` — process: A compact, JSON-safe snapshot of one colony (pure read, getattr-guarded for pre-feature pickles).; output: `Dict[str, Any]`.
- Function `snapshot(sim, since_step: Optional[int]=None)` — process: SL1: a compact per-turn snapshot of the whole game (pure read, no RNG).; output: `Dict[str, Any]`.
- Function `hotspots(world, prev_voxels, prev_ownership, top: int=3)` — process: SL4: named-region counts of cells whose voxel type OR ownership changed since the last logged line.; output: `List[Dict[str, Any]]`.
- Function `_build_prompt(rows: List[Dict[str, Any]], standings: Optional[Dict[int, Dict[str, Any]]]=None)` — process: A bounded chronicler prompt: the season arc, the ranked standings movement (SL5), the surviving; output: `str`.
- Function `_ollama(host: str, model: str, prompt: str, timeout: float=120.0)` — process: One local Ollama /api/generate call. Returns the text, or None on any failure (fail-soft).; output: `Optional[str]`.
- Class `StoryLog` — SL1-SL2: append a JSON line per logged step; optionally batch every `summarize_every` lines to a local

## `sim/tactical_substrate.py`

Minimal Conway/StarCraft RPG Voxel-Physics Substrate (T18).

**Constants:** `STAMINA_MAX`, `_COVER_VOXEL_NAMES`.

- Function `ensure_tactical_fields(unit)` — process: Lazily attach minimal tactical fields to a SandKing (v2.16 checkpoint safe).; output: `None`.
- Function `spend_stamina(unit, cost: float)` — process: Spend stamina if available; return True on success.; output: `bool`.
- Function `regen_stamina(unit, amount: float=1.5)` — process: Regenerate stamina up to max_stamina.; output: `float`.
- Function `in_reach(atk_pos: Tuple[int, int, int], def_pos: Tuple[int, int, int], atk_feats: Sequence[str]=(), has_spear: bool=False)` — process: Check 3D Chebyshev horizontal & vertical reach.; output: `bool`.
- Function `cover_and_elevation_mods(world, atk_pos: Tuple[int, int, int], def_pos: Tuple[int, int, int])` — process: Return (elevation_hit_mod, defender_cover_mitigation) from real 3D voxels.; output: `Tuple[int, int]`.
- Function `update_tactical_state(unit)` — process: Update unit.tactical_state from HP; preserves SHAKEN if still > 0 HP.; output: `str`.
- Function `wounded_penalty(unit)` — process: -1 check penalty when WOUNDED or SHAKEN.; output: `int`.
- Function `resolve_dc_check(rng, modifier: int, dc: int)` — process: Unified d20 check: natural 1 fails, natural 20 succeeds.; output: `Tuple[bool, int]`.
- Function `apply_feat_combat_mods(atk_feats: Sequence[str], def_feats: Sequence[str], moved_steps: int=0, allied_adj: bool=False)` — process: Return (hit_mod, dmg_mod, def_mod) from up to 2 composable feats.; output: `Tuple[int, int, int]`.
- Function `aid_downed(rng, healer, target, healer_feats: Sequence[str]=())` — process: Attempt to stabilize a DOWNED ally (DC 10, DC 8 with AID_SALVAGE).; output: `bool`.
- Function `check_parting_strike(rng, mover, old_pos: Tuple[int, int, int], new_pos: Tuple[int, int, int], enemies: Sequence, mover_feats: Sequence[str]=(), allied_adj: bool=False)` — process: Trigger 1 free +2 parting strike when leaving adjacent awake melee enemy.; output: `int`.

## `sim/tech.py`

Technology & Civilization data (SPEC_TECH).

**Constants:** `TECH_FOREIGN`, `TECH_NATIVE`, `TECH_REGISTRY`, `TECH_TICK`, `TECH_PRACTICE_XP`, `TECH_LEARN_XP`, `TECH_OBSERVE_RANGE`, `TECH_OBSERVE_XP`, `TECH_GRAIN_COST`, `TECH_GRAIN_XP`, `FARM_YIELD_BONUS`, `METAL_WEAPON_BONUS`, `METAL_PICK_BONUS`, `PLOW_COST_BONUS`, `MASON_WALL_BONUS`, `HYDRO_SOURCES_ENABLED`, `HYDRO_TICK`, `HYDRO_CAP`, `HYDRO_FLOW_RATE`, `HYDRO_SETTLE_MIN`, `HYDRO_SOURCE_LEVEL`, `HYDRO_EVAP_RATE`, `HYDRO_IRRIG_GROWTH`, `HYDRO_CHANNEL_LEN`, `HYDRO_RESERVOIR_RADIUS`, `HYDRO_RESERVOIR_DEPTH`, `HYDRO_RESERVOIR_ABSORB`, `TECH_RESEARCH_XP`, `CATAPULT_RELOAD`, `CATAPULT_RANGE`, `CATAPULT_DAMAGE`, `CATAPULT_SPLASH`, `GUNPOWDER_ATTACK`, `MATERIALS`, `CRAFT_RECIPES`, `CRAFTED_EFFECTS`, `NATIVE_TOOL_RECIPES`, `CALTROP_COUNT`, `CALTROP_DAMAGE`.


## `sim/telemetry.py`

Telemetry & the regression tool (SPEC_TOOLS.md).

**Constants:** `TELEMETRY_INTERVAL`, `TELEMETRY_HISTORY`, `TOOL_NUDGE`, `REGRESSION_BACKENDS`.

- Function `_new_ring()` — process: Module-level factory so the defaultdict pickles (no lambda).; output: `deque`.
- Class `Telemetry` — A bounded per-colony ring of environment stats (TL1). Pickles
- Function `_fit_sklearn(steps: np.ndarray, food: np.ndarray)` — process: process OPEN; inspect source; output: `Tuple[float, float]`.
- Function `_fit_numpy(steps: np.ndarray, food: np.ndarray)` — process: process OPEN; inspect source; output: `Tuple[float, float]`.
- Function `_fit(steps: np.ndarray, food: np.ndarray)` — process: process OPEN; inspect source; output: `Tuple[float, float, str]`.
- Function `predict_food(rows: List[dict], horizon: int=TELEMETRY_INTERVAL)` — process: TL2: fit food vs step over recent rows, extrapolate one horizon; output: `Optional[Tuple[float, float]]`.

## `sim/thought_vocabulary.py`

Build thought_vocabulary.json: embedding-derived word clusters per anchor.

**Constants:** `GLOVE_URL`, `CACHE_PATH`, `OUT_PATH`, `VOCAB_SIZE`, `NEIGHBORS_PER_ANCHOR`, `MIN_SIMILARITY`, `ANCHOR_SEEDS`, `BLOCKLIST`, `GLOBAL_BLOCK`, `CURATED_OVERRIDE`, `FALLBACK`.

- Function `download_vectors()` — process: Fetch (or reuse) the GloVe archive; returns the local path.; output: `str`.
- Function `load_top_vocab(path: str, size: int=VOCAB_SIZE)` — process: First `size` frequency-ordered entries, plus vectors for any anchor; output: `unannotated`.
- Function `build_clusters(words, matrix, seed_vecs)` — process: M9: exclusive nearest-neighbor clusters per anchor, mild -> seed.; output: `unannotated`.
- Function `main()` — process: process OPEN; inspect source; output: `None`.

## `sim/tile_atlas.py`

SPEC_GRAPHICS Phase 4 — the image-atlas TILESET core (pure, pygame-free).

**Constants:** none detected.

- Function `_matches(key: str, patterns: List[str])` — process: True if key matches any pattern; a trailing '*' is a prefix wildcard, else exact match.; output: `bool`.
- Class `TileAtlas` — A loaded image tile pack: key -> RGBA tile (np.uint8 (ts, ts, 4)), plus the tinted-key patterns.

## `sim/tongue.py`

SPEC_TONGUE TG1 — the masked-prediction head ("the Tongue"), an ADDITIVE learned component.

**Constants:** `TONGUE_ENABLED`, `TONGUE_LR`, `TONGUE_MASK`, `TONGUE_HIDDEN`, `TONGUE_ACC_DECAY`, `READ_REACH_DEFAULT`, `NEG_SAMPLING`, `COMPREHENSION_EMA`, `LP_EMA`, `JLENS_DARK`, `VOCAB_EXTEND_ENABLED`, `GLOVE_DIM`, `TONGUE_OBEY_MIN`, `_FRAME_PAL`, `TONGUE_NEW_PER_READ`.

- Function `_neighbors_per_anchor()` — process: Neighbors pulled per anchor — REUSED from the system's sparse-code width (neural_hive.KANERVA_ACTIVE, i.e.; output: `int`.
- Function `extended_vocab(anchors, glove, m: int=None)` — process: SPEC_VOCAB_EXTEND (pure): the anchors (ids preserved) followed by their deduped top-m GloVe cosine neighbors —; output: `unannotated`.
- Class `TongueSystem` — SPEC_TONGUE — the shared masked-mind + per-colony comprehension. One head (TG1), per-colony meters (TG4), the
- Class `TokenSpace` — A shared embedding over the vocabulary, GloVe-seeded then learned. Pure numpy so it loads/tests without torch;
- Function `compliance(comprehension: float, loyalty: float, alignment: float)` — process: SPEC_TONGUE TG5: the probability-like compliance score. A breached, resentful (low-loyalty) or; output: `float`.
- Function `obeys(comprehension: float, loyalty: float, alignment: float, threshold: float=TONGUE_OBEY_MIN)` — process: process OPEN; inspect source; output: `bool`.
- Class `VolleyStats` — SPEC_TONGUE TG6: over a rolling window of per-volley scalars, report the Tukey quantile moving averages
- Class `ChatLog` — SPEC_TONGUE TG6: append per-volley keeper⇄colony exchanges to <run>.chat.md + a .jsonl sibling (gitignored
- Function `frame_array(sim)` — process: (H, W, 3) uint8 top-down snapshot with subsurface reveal: topmost non-air voxel colored; a column with an; output: `unannotated`.
- Function `strobe_frame_b64(sim, scale: int=4)` — process: The TG7 frame as a base64 PNG for the volley JSONL. None on any failure (non-critical).; output: `Optional[str]`.
- Function `next_to_learn(progress: Dict[str, float])` — process: SPEC_TONGUE TG9: the token to read into next = the one with maximal LEARNING PROGRESS (rate of error; output: `Optional[str]`.
- Function `_words(text)` — process: Lowercased word tokens (letters only) from a string or an already-split list.; output: `List[str]`.
- Function `curriculum_order(texts: List, known_words)` — process: SPEC_TONGUE TG9 — comprehensible input (Krashen i+1): read the texts with the FEWEST unlearned words first. A; output: `List`.
- Function `chunk_sequences(words: List[str], size: int=12)` — process: TG9: split a passage into individual sequences (chunks) — read each on its own, then the aggregate.; output: `List[List[str]]`.

## `sim/unit_facets.py`

DF-inspired bounded per-unit facets: Skills, Items, Preferences, Thoughts, Dispositions.

**Constants:** `LABOR_ROLES`, `SKILL_TIERS`, `PREFERENCE_KEYS`, `DISPOSITION_KEYS`, `FEAT_REGISTRY`, `FLAVOR_FEATS`, `_LABOR_TO_PREF`, `_ITEM_LABOR_BONUS`, `_EIGEN_TO_DISP`, `_EIGEN_TO_PREF`.

- Class `UnitSkills` — Bounded [0.0, 1.0] skill proficiencies across core DF-inspired labors.
- Class `UnitItems` — Bounded per-unit inventory (max 4 items) compatible with tech.py.
- Class `UnitPreferences` — Signed [-1.0, 1.0] affinity for environments/tasks.
- Class `UnitThought` — Single bounded thought/mood event.
- Class `UnitDisposition` — Four normalized personality facets [0, 1] (neutral 0.5) + stress [0, 1].
- Class `UnitFacets` — Unified DF-inspired facet bundle attached to an individual SandKing.
- Function `project_from_eigen(eigen_4d: Sequence[float], caste_bias: Optional[Dict[str, float]]=None, rng=None, randomness: float=0.15)` — process: Project a 4D hereditary house eigen-vector into DF disposition & preferences.; output: `Tuple[UnitDisposition, UnitPreferences]`.
- Function `growth_stress_polarity(facets: UnitFacets)` — process: Signed [-1, 1] state polarity: positive = Growth, negative = Stress.; output: `float`.
- Function `effective_disposition(facets: UnitFacets)` — process: Apply persona-style Growth/Stress polarity shifts to base disposition traits.; output: `Dict[str, float]`.

## `sim/workshops.py`

Zerg-style Brood-Organ workshops for DRQ MAW/Spawn (SPEC_MAW_BRAINS_DF T9).

**Constants:** `ORGAN_TYPES`, `_GOAL_TO_TOOL_ORDER`, `_GOAL_TO_MORPH_SKILL`.

- Class `BroodOrgan` — A single living Zerg-style workshop organ owned by a colony.
- Function `place_organ(organs: List[BroodOrgan], organ_type: str, pos: Tuple[int, int, int], max_organs: int=3)` — process: Grow a new BroodOrgan if under cap and position is unoccupied.; output: `Optional[BroodOrgan]`.
- Function `_can_afford(recipe: Dict[str, int], ore: Dict[str, int], wood: int, bone: int)` — process: process OPEN; inspect source; output: `bool`.
- Function `_consume(recipe: Dict[str, int], ore: Dict[str, int], wood: int, bone: int)` — process: process OPEN; inspect source; output: `Tuple[int, int]`.
- Function `tend_organ(organ: BroodOrgan, facets, ore: Dict[str, int], wood: int, bone: int=0, goal_tag: str='balanced')` — process: Tend a BroodOrgan with a Spawn unit.; output: `Tuple[Optional[str], int, int, float]`.
- Function `serialize_organs(organs: Optional[List[BroodOrgan]])` — process: process OPEN; inspect source; output: `List[dict]`.
- Function `deserialize_organs(data: Optional[List[dict]])` — process: process OPEN; inspect source; output: `List[BroodOrgan]`.

## Planned MAW adaptation port — 2026-12-21 (REQ-034–036, UC-107)

- `sim/working_memory.py :: WorkingMemory.step, read` (flat-connectivity port of brains `cortical_memory.py`).
- `sim/sandkings.py :: MAW_WORKING_MEMORY_ENABLED, MAW_MOTIF_ENABLED, MAW_POLARITY_ENABLED; SandKingsSimulation._maw_memory_tick, _share_motif, _polarity_rate`; `Colony.maw_working_memory`.
