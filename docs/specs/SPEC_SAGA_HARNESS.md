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

## SH6 — Cross-age repetition fix (2026-07-26)

**Gap found (user report, live screenshot):** consecutive Age entries repeated long phrases
near-verbatim across different houses/steps — template regurgitation, not a narrative tracking real
change. `prev_saga` continuity (the raw previous-age TEXT, instructed "do NOT restate it") existed but
was fighting a STRUCTURED digest that fed the chronicler the identical facts twice in a row whenever a
house's qualitative state hadn't actually moved.

Two root causes, both in `_digest()` (SH2's `gather`-equivalent, called from `_chronicler_node`):
1. **Snapshot, not diff.** `_digest()` rendered every living house's full bullet (move/war/drive/
   food_word/craft/mood) every age, even when nothing had changed — producing byte-identical digest
   lines age-over-age for a house in a stable state (an ongoing siege, steady rations).
2. **Fixed "word-mapped signal" strings.** Each qualitative bin mapped to exactly ONE phrase
   (`"RISING"`, `"bent on {drive}"`, `"armed with {craft}"`, ...), so two DIFFERENT houses in the same
   bin rendered the identical substring, and the LLM tended to echo it back near-verbatim.

**Fix, `_digest()` (now returns `(text, bits_by_house_id)` instead of just `text`):**
- Each house's underlying facts collapse to a bit-tuple `(move_label, war_target, drive, food_word,
  craft, mood)`. Compared against `state['prev_digest_bits']` (threaded in via `SagaState`, sourced
  from `CasterThread._last_digest_bits`, mirroring the existing `_last_saga` pattern): UNCHANGED bits
  render a terse `"- HouseName: unchanged — {at war with X | at peace}."` line instead of the full
  bullet; CHANGED (or first-seen) bits render the full line as before.
- `_chronicler_node` returns `digest_bits` alongside `saga` so `build_saga()`'s caller can persist it
  as next age's `prev_digest_bits`. **`build_saga()`'s return type changed**: `Optional[str]` →
  `Tuple[Optional[str], Dict[int, tuple]]` — `(None, {})` on any failure (SH1's fail-soft contract is
  unchanged, only the shape of the "nothing happened" sentinel is). All three callers
  (`saga_cast.CasterThread.run()`, `story_log.StoryLog._summarize()`, `tools/mouse_saga_graph.py`)
  updated to unpack the tuple.
- Fixed phrase strings become small synonym pools (`_MOVE_WORDS`, `_DRIVE_FRAMES`, `_FOOD_FRAMES`,
  `_CRAFT_FRAMES`, `_MOOD_FRAMES`), selected via `_vary(pool, *seed_parts)`: a LOCAL
  `random.Random(seed_string)` instance seeded from `(house_id, step, field)` — deterministic per
  house/age/field (reproducible, testable) but not collapsed to one fixed string across houses/ages.
  **Preserves SH1/SH3's purity invariant** ("consumes NO RNG"): this is a separate `Random` instance
  seeded from plain data, never the global `random` module, so it cannot perturb or be perturbed by
  the sim's own RNG stream.

**Fallback continuity gap closed, `saga_cast.narrate()`:** the plain single-call fallback (used
whenever `build_saga()` raises or returns `(None, ...)`) had NO continuity mechanism at all — the most
repetition-prone path, silently reached on any LangGraph/Ollama hiccup. `narrate()` gained a
`prev_saga: str = ""` parameter; when non-empty, the same continuity-instruction block used by
`_chronicler_node` is prepended to its prompt. `CasterThread.run()` now passes
`prev_saga=self._last_saga` into the fallback call (line already tracked `_last_saga` for the graph
path; this is a one-line addition to also feed the fallback).

**Acceptance (`tests/test_saga_graph.py`, no live Ollama required):**
- `_digest()`: an unchanged house renders the terse form on a repeat call with matching
  `prev_digest_bits`; ANY single changed bit (tested: `food_word`) makes that house render fully while
  an untouched sibling stays terse in the SAME call (proves the diff is per-house, not global).
- The terse "unchanged" line still carries war/peace state.
- `_vary()` is deterministic for a fixed seed and produces more than one distinct output across a
  spread of seeds (not a disguised no-op).
- Two different houses in the identical qualitative bin, sampled across 8 ages, produce more than one
  distinct rendering (the direct proof the fixed-string mapping was replaced).
- `narrate()`'s constructed prompt (HTTP call mocked) includes the continuity block iff `prev_saga` is
  non-empty.
- Explicitly out of scope for SH6: a post-hoc repetition detector/retry loop, and
  `story_log._build_prompt` (the separate batch summarizer's own stateless-prompt gap) — left as
  follow-ups, not attempted here.
