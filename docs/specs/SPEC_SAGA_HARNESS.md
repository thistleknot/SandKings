# SPEC — Saga harness: role-agents grounded in real sim state, rolled up via a light LangGraph

Status: SPEC (design-before-build). ADVANCED-tier + fail-soft: the game plays identically without it.
Companion to SPEC_STORY_LOG (SL1–SL5); it REPLACES the single monolithic saga call with a role-decomposed
graph when available, and FALLS BACK to the existing single call otherwise.

## Governing intent

The saga is one monolithic Ollama prompt today (`saga_cast.narrate`, `story_log._build_prompt`). Make it "pop
and have real crunch": decompose into **role point-tasks on a weak model that roll up** on a strong model,
through a **light LangGraph**, with each role **grounded in real sim signals** (no hallucinated events). Roles =
the terrarium's own entities: the **Maw** (the queen's will), the **Manager/King** (the war-council), the
**Herald** (the swarm's pheromone consensus).

## SH1 — Dependency + fail-soft boundary (load-bearing)

- LangGraph pulls `langchain-core` → `pydantic-core` (Rust); it lives in `requirements-advanced.txt`, NOT core
  ([[c-drive-is-perfile-symlink-farm]] applies to new files). The saga is already an opt-in enrichment, so this
  is the right tier.
- **Require:** the harness module (`sim/saga_graph.py`) is imported LAZILY inside the saga paths only.
  **Guarantee:** `build_saga(...)` returns `None` on ANY failure — `langgraph` absent (ImportError), Ollama
  unreachable, or a node error — and the caller falls back to the existing single-call saga.
  **Maintain:** with the harness/langgraph absent, `saga_cast`/`story_log` behave byte-identically to today; the
  core `run_tests.py` battery (which never exercises the saga path) stays green.
- Nodes call Ollama via a local fail-soft `urllib` `_ollama()` (the one already in `story_log.py:178`), NOT a
  `langchain-ollama` binding — the only new dep is `langgraph` itself. "Very light."

## SH2 — The graph (`sim/saga_graph.py`)

`langgraph.StateGraph` over `SagaState` (TypedDict): `{prev, cur, events, standings, houses, dispatches, saga}`.
Nodes, fan-out → fan-in:
- `gather` — PURE python, no LLM: build per-house grounded context (SH3). Consumes NO RNG.
- `maw` / `manager` / `herald` — the point-task nodes, each a WEAK model call (`qwen3.5-oc:0.8b`) over a tight
  role-specific context; each emits one terse dispatch. Fail-soft per node (empty → dispatch omitted).
- `chronicler` — the STRONG model (`qwen3.5-oc:4b`) rolls the dispatches + events + SL5 standings into the
  3–5 sentence saga (the existing narrator voice/constraints: grim, grounded in the tank, no invented events).

**Edges:** `START → gather → [maw, manager, herald] (parallel) → chronicler → END`.
**Conditional crunch:** skip `manager` when no house is at war; skip `herald` when `STIGMERGY_ENABLED` is off or
trails ≈ 0. The chronicler tolerates any subset of dispatches.
**Model policy:** ALL point nodes share ONE small model (bounds Ollama single-GPU model-reload thrash to 2
loads/run — the point model once, then the 4b once). Point/rollup models are constants, CLI-overridable.

## SH3 — Grounding signal map (pure reads, no RNG — preserves saga purity)

- **Maw ← `colony.maw_directive`** (d0–d6 aggression/mobility/verticality/forage + affordance channels,
  `sandkings.py:511-513`; archetype mapper `:2659`) + `colony.maw.food_stored` vs starvation → the queen's will
  (hoard / expand / dig / war).
- **Herald ← `sim.pheromones.trails`** (`PheromoneLayer`, `sandkings.py:1715`; channels
  `FOOD_TRAIL/DANGER/TERRITORY/RALLY`, `:1709`): per colony sum each channel → the DOMINANT channel is the swarm's
  **consensus mood** (foraging / alarmed / expanding / mustering). This is "pheromone consensus routed through a
  role." Any binning uses a DERIVED cut (channel argmax / share), never an authored threshold
  ([[no-authored-threshold-constants]]).
- **Manager ← diplomacy** (`war_target`, `at_war`) + `techs` + `territory` + `wealth` (fields already in
  `story_log._colony_row`) → the king's war-council dispatch.
- Reuse: `story_log.snapshot()`, `standings.Standings`/`format_standings` (SL5), `sim.colony_thoughts()` (J-lens).

## SH4 — Wiring (both paths, one harness)

- `saga_cast.CasterThread.run()` — try `saga_graph.build_saga(...)`; `None` → existing `narrate(...)`.
- `story_log.StoryLog._summarize()` — try `saga_graph.build_saga(...)` (batch rows → prev=rows[0], cur=rows[-1]);
  `None` → existing `_ollama(_build_prompt(...))`.

## SH5 — Acceptance (mouse-first, per the quality-gate rule)

- `tools/mouse_saga_latency.py` — measure point-model, rollup-model, reload, and full graph-run wall time; SIZE
  the caster `interval` from it. Proceed to live wiring only if a run fits ≤ ~90s; else use staggered
  accumulation (one role-node per tick, rollup every K ticks). Batch (`StoryLog`) is latency-tolerant → lands
  first regardless.
- `tools/mouse_saga_graph.py` — one graph run on a FIXED synthetic snapshot; the grounded dispatches (maw will /
  pheromone mood / war council) must appear and roll into a coherent 3–5 sentence saga.
- Fail-soft proof: with `langgraph` un-importable, `build_saga → None` and both paths emit the current saga
  unchanged; battery green.
