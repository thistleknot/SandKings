# Spec: Dynamic Population & Succession

Layer: **Structural** (constants, per-colony lifecycle fields, the bounded-pool
transitions) + **Behavioral** (population breathing, live succession, the slot-scrub
choke point) + **Requirements** (the flag-off identity-at-neutral guarantee). Governs
`sandkings.py` colony construction, the respawn spine, and the pool of colony slots.

> **STATUS: shipped through Phase 6, baseline-ON in the live game.** The entrypoint
> constructs the sim with `dynamic_population=True` (`sandkings.py:10662`) — there is
> no `--dynamic` CLI flag; the decision record's claim of one is stale (see the
> Provenance note below). The module master flag `DYNAMIC_POPULATION` stays `False`
> (`:67`) and the constructor defaults to it when the arg is omitted (`:2119`), so the
> regression battery — which constructs at the default — remains byte-identical
> (`tests/test_population.py::test_pop1_identity_flag_default_off`). This document
> describes the SHIPPED runtime (§1-§6); the original Phase-0 scaffolding-only design
> is preserved as **Appendix A** for historical record, not current behavior.

Governing decision record: `docs/decisions/2026-07-11-dynamic-population-and-succession.md`
(exists — see the Provenance correction below; an earlier draft of this spec incorrectly
claimed it did not).

---

## 0. Provenance & corrections

**Correction (2026-07-25): the governing decision record exists.** An earlier draft of
this spec (Appendix A §0) stated `docs/decisions/2026-07-11-dynamic-population-and-succession.md`
"does not exist in the repo." That claim is now itself the stale artifact — the file is
146 lines, substantive: bounded-pool rationale, the succession model, a phase-by-phase
build log through Phase 9, and the load-bearing death-loop-skip bug fix (§2 below). Cite
it as the governing record going forward.

**Two corrections to the decision record itself (do not edit that file — it is a dated
log; corrections live here):**
- **D1 — no `--dynamic` CLI flag exists.** The decision record (line 132) says the
  runnable game turns dynamic population on "with `--dynamic` (a `dynamic_population`
  ctor arg threaded through `sandkings.py main()`)." No such flag is defined anywhere
  (`grep -rn "add_argument.*dynamic"` returns nothing). The entrypoint passes
  `dynamic_population=True` **unconditionally** (`sandkings.py:10662`) — baseline-ON,
  not opt-in. The ctor arg itself is real and correctly documented; only the CLI-flag
  claim is stale.
- **D2 — the flag does not "flip on only in Phase 9."** The decision record (line 49)
  states the flag flips on only when "the legacy fork is deleted." Shipped: baseline-ON
  today, and the legacy respawn spine (`_check_maw_deaths → pending_respawns →
  _process_respawns → _respawn_colony`) is NOT deleted — it survives as the fallback
  path for a colony with no reclamation-eligible heir (`_fail_succession` routes back
  into it). Both paths coexist permanently; there is no planned deletion.
- **D3 — scrub-inventory count.** `_deactivate_slot`'s own docstring (`sandkings.py`)
  said "23-surface" at one point while this spec's table has 25 rows and
  `SLOT_SCRUB_SURFACES` has 26 tuples (24 distinct scrub ops; two rows — territory, at_war
  — were added after the original 23 were drafted, and one row, `units`, and one,
  `slot_liveness`, are structural rather than field-comparable). The table in §5 below is
  authoritative; if the code docstring's count ever drifts again, this spec wins.

Provenance keys used below: **[prov:C]** from the governing decision record;
**[prov:V]** verified directly against `sandkings.py` at spec time (line numbers cited
inline — expect drift as the file grows; the identifier names are load-bearing, not the
line numbers).

---

## 1. The bounded pool (Phases 1 + 6 — structural)

A fixed pool of `MAX_COLONIES` slots. `num_colonies` (the seed count at construction,
3-5 typically) start `ACTIVE`; the remainder start `DORMANT` placeholders. The pool
never grows past `MAX_COLONIES` and never shrinks below `MIN_ACTIVE_COLONIES` without
founding immediately contesting the floor.

### 1.1 Constants (`sandkings.py`, module scope)

| Constant | Value | Line | Meaning |
|---|---|---|---|
| `MAX_COLONIES` | `8` | `:66` | fixed slot-pool cap |
| `DYNAMIC_POPULATION` | `False` | `:67` | master flag; module default keeps the battery byte-identical |
| `MIN_ACTIVE_COLONIES` | `2` | `:73` | liveness floor — below this, founding fills in urgently |
| `EQUILIBRIUM_COLONIES` | `4` | `:133` | natural equilibrium (not a hard cap — a target band) |
| `FOUND_FILLIN_CHANCE` | `0.02` | `:134` | per-tick base chance a DORMANT slot fills when sparse |
| `BUD_FOOD` | `320` | `:135` | maw hoard threshold that lets a prosperous house bud |
| `BUD_CHANCE` | `0.01` | `:136` | per-tick chance a prosperous house buds when crowded |
| `POP_TICK_INTERVAL` | `50` | `:137` | steps between population-breathing evaluations |
| `SPARTAN_LOYALTY` | `0.7` | `:129` | colony-genome loyalty gate for a Spartan heir to rise |
| `SPARTAN_BOOST` | `1.3` | `:130` | stat/net multiplier on a successful molt/reclamation |
| `SUCCESSION_WINDOW` | `800` | `:131` | steps a live succession window stays open |

**Require/Guarantee/Maintain (pool shape):**
- **Require:** `0 < num_colonies <= MAX_COLONIES` at construction.
- **Guarantee:** `len(self.colonies) == MAX_COLONIES` whenever `dynamic_population` is
  True (seed colonies + padded `DORMANT` placeholders); `len(self.colonies) ==
  num_colonies` when it is False (today's shape, unchanged).
- **Maintain:** the pheromone channel axis is sized to `MAX_COLONIES` whenever dynamic
  (`pher_channels = MAX_COLONIES if self.dynamic_population else num_colonies`,
  `sandkings.py:2121`) — every slot, including DORMANT ones, has a live pheromone
  channel reserved from construction, so founding never needs to resize the array.

### 1.2 Construction sequencing

`SandKingsSimulation.__init__` (`:2104-2124`) resolves `dynamic_population` BEFORE
sizing the pheromone layer, so the channel axis matches the eventual pool shape from
step 0:
```
self.dynamic_population = (DYNAMIC_POPULATION if dynamic_population is None
                           else bool(dynamic_population))
pher_channels = MAX_COLONIES if self.dynamic_population else num_colonies
self.pheromones = PheromoneLayer(self.world.dimensions, pher_channels)
```
`_pad_dormant_slots` (`:9310-9325`) then seats `Colony` placeholders for
`range(len(self.colonies), MAX_COLONIES)`: `maw.alive=False`, empty `units`,
`house=""`, `genome.loyalty=0.0` (never triggers reclamation), `pop_state=POP_DORMANT`.
These are invisible and skipped by every `is_alive()` guard until founding activates
them (§3).

---

## 2. Lifecycle state machine

`colony.pop_state ∈ {ACTIVE, SUCCESSION, DORMANT}`. This table is the piece that did
not exist anywhere before this spec revision — it is the load-bearing undocumented fact
of the whole arc.

| Edge | Method | Trigger | Guard |
|---|---|---|---|
| (construction) → DORMANT | `_pad_dormant_slots` (`:9310`) | pool padding at sim construction | `dynamic_population` True |
| DORMANT → ACTIVE | `_found_colony` (`:9327`) | fill-in or budding, called from `_population_tick` | a `DORMANT` slot exists |
| ACTIVE → SUCCESSION | `_begin_succession` (`:9561`), called from `_check_maw_deaths` (`:8959-8964`) | maw dies, a free unit survives | `dynamic_population` True, not already `SUCCESSION` |
| SUCCESSION → ACTIVE (Restored) | `_molt_aspirant` (`:9606`), called from `_succession_tick` | window elapses with a live aspirant | `step_count >= succession_until` |
| SUCCESSION → DORMANT (extinguished, subjugated) | `_fail_succession` (`:9629`) | the aspirant dies mid-window | aspirant absent from `colony.units` |
| ACTIVE → ACTIVE (reclaimed, via respawn spine) | `_respawn_colony`'s loyalty fork (`:9370-9424`) | house fully wiped (no surviving free unit for `_select_aspirant` to pick) but `genome.loyalty >= SPARTAN_LOYALTY` | `dynamic_population` True, house non-empty, not `DORMANT` |

**Revision (Phase 10 — proto-queen for every house):** succession entry is no longer
gated on `genome.loyalty >= SPARTAN_LOYALTY` — ANY fallen house with a surviving free
unit gets a warrior's attempt. Loyalty still scales success odds and `SPARTAN_BOOST`
sizing on a successful molt; it no longer decides whether the attempt happens at all.

**There IS now an edge into DORMANT outside construction: SUCCESSION → DORMANT, via
`_fail_succession` → `_deactivate_slot`.** This supersedes the earlier claim in this
section (now historical) that dormancy was created only at construction. When the
Spartan heir falls mid-window, the house is extinguished for good: no
`pending_respawns` entry is scheduled, so the slot does NOT rejoin the ordinary respawn
spine. It only refills later through `_population_tick`'s ordinary fill-in/budding odds
(§3), the same as any other `DORMANT` slot. The house's surviving caste (honor guard +
any revolt-freed siblings still in `colony.units`) is subjugated by a living rival
rather than corpsed — preferring the house's own `war_target` if it is still alive,
else the nearest living colony (`_disposition_nearest`); only if no living colony
exists at all do survivors fall back to the corpse behavior, since there is nothing to
subjugate them to. A house that instead molts successfully (Restored), or is wiped
outright with no aspirant to stand (the ordinary respawn spine, or `_respawn_colony`'s
loyalty fork below), still never goes `DORMANT` — only a FAILED live succession does.

**Correctness invariant, not an optimization (D2 in the decision record; the load-bearing
bug the decision record's own build log names):** `_check_maw_deaths` (`:8899-8926`)
skips any colony whose `pop_state` is `DORMANT` or `SUCCESSION` at the top of its loop
(`:8904-8912`). Without this skip, a `SUCCESSION` colony (queen already dead, aspirant
alive) is re-processed as a fresh death every single step — the death cascade re-corpses
the aspirant one step after the window opens, and the succession mechanic can never
complete. This is not a performance shortcut; removing it breaks succession outright.

---

## 3. Population breathing (Phase 6 — behavioral)

`_population_tick` (`:9343-9379`), called from `step()` only when `dynamic_population`
is True (`:2707-2709`), on a `POP_TICK_INTERVAL`-step cadence:

```
if step_count % POP_TICK_INTERVAL != 0: return
dormant = [colonies with pop_state == DORMANT]
if not dormant: return
active = count of ACTIVE-or-otherwise-alive colonies

# FILL-IN: sparse board -> unused real estate invites a fresh house
if active < EQUILIBRIUM_COLONIES:
    deficit = (EQUILIBRIUM_COLONIES - active) / EQUILIBRIUM_COLONIES
    chance = FOUND_FILLIN_CHANCE * (1.0 + deficit)
    if active < MIN_ACTIVE_COLONIES: chance *= 3.0   # urgent below the floor
    if random() < chance:
        _found_colony(dormant[0])
        return

# BUDDING: crowded board, a prosperous house buds a daughter
if EQUILIBRIUM_COLONIES <= active < MAX_COLONIES:
    rich = [alive, ACTIVE colonies with food_stored >= BUD_FOOD]
    if rich and random() < BUD_CHANCE:
        parent = richest(rich)
        parent.maw.food_stored -= BUD_FOOD // 2   # the surplus pays for the daughter
        _found_colony(dormant[0], parent=parent)
```

`_found_colony` (`:9327-9341`) reuses `_respawn_colony` to seat a fresh maw/genome/
starter-workers in the DORMANT slot, then sets `pop_state = ACTIVE`; when `parent` is
given (a bud) the daughter inherits `parent.house` and `generation = parent.generation
+ 1` — a cadet branch, same as an ordinary respawn's inheritance rule.

**RNG discipline (what preserves POP-1 identity):** every `random.random()` call in
`_population_tick` is reached ONLY from the `if getattr(self, 'dynamic_population',
False):` guard at the `step()` call site (`:2707`). At the module default
(`dynamic_population=False`), this method is never called — zero RNG draws, zero state
mutation, byte-identical to a build that never shipped this section.

**Equilibrium is a measurable band, not a promise.** `EQUILIBRIUM_COLONIES = 4` sets
where budding starts competing with fill-in, not a target the sim enforces exactly —
the decision record's smoke test observed the population breathe in the 2-6 range over
a 4000-step run. The decision record's "~30-60% succession rise-rate" figure is
likewise a **tuning target**, not a blocking acceptance clause (§6 POP-11 tests the
mechanism fires correctly, not a specific rate).

---

## 4. Succession (Phases 2-5, 10 — behavioral)

When ANY house's queen dies with a surviving free unit, the house does not respawn as
a fresh cadet — a Spartan heir resists the collapse and, after a live window, either
reclaims the line (Restored) or falls (extinguished, subjugated). Entry is no longer
loyalty-gated (Phase 10 revision, below); `genome.loyalty` still scales the odds and
sizing of a successful molt.

### 4.1 The happy path

1. **`_select_aspirant`** (`:9382-9390`): from the fallen colony's surviving FREE units
   (`laboring_for < 0`), prefer a soldier, else the healthiest unit. Returns `None` if
   the house was wiped — falls through to the ordinary respawn cascade (where the
   `_respawn_colony` loyalty fork, §4.3, is the second chance).
2. **`_begin_succession`** (`:9392-9410`, Phase 2 collapse-madness): enters
   `pop_state = SUCCESSION`, stamps `succession_until = step_count + SUCCESSION_WINDOW`,
   marks the aspirant (`is_aspirant = True`). Non-heir free units mostly collapse
   (corpsed) — a 2-unit honor guard survives; subjugated siblings are KEPT (retained
   for the Phase-5 revolt surge, not corpsed). The queen's maw voxel becomes a corpse.
3. **`_succession_tick`** (`:9412-9435`), every step while any colony is `SUCCESSION`:
   - **Phase 4 (psionic growth):** the aspirant's `genome.brain_hidden` ramps
     `× 1.02 + 0.5` each tick, capped at 64 — the mind grows toward the molt.
   - **Phase 5 (revolt surge):** every subjugated sibling (`laboring_for >= 0`) is
     freed (`laboring_for = -1`) with `defiance = 1.0` — they never submit, they rally.
   - **At window end** (`step_count >= succession_until`): if the aspirant is still in
     `colony.units`, molt (`_molt_aspirant`); if it died mid-window, extinguish
     (`_fail_succession`).
4. **`_molt_aspirant`** (`:9437-9458`, the terminal molt, SPEC_METAMORPHOSIS-adjacent):
   the aspirant unit is removed and BECOMES the new `Maw` at its own position.
   `genome.loyalty *= SPARTAN_BOOST` (capped 1.0), `genome.brain_hidden *=
   SPARTAN_BOOST`, `genome.use_neural = True` (the augmented net), `memory_augment`
   floors to 1. `pop_state → ACTIVE`, `reclaimed = True`, generation increments, a
   `RESTORED` chronicle event fires. Same house, same colony_id, continuous lineage —
   the multi-generation dynasty case the decision record's smoke test observed
   (Maul-Den I→II→III).
5. **`_fail_succession`** (`:9629-9660`, Phase 10 revision): the heir fell — the house
   is extinguished for good, no guaranteed replacement. Captor selection: the house's
   own `war_target` if that colony is still alive, else `_disposition_nearest` (nearest
   living colony by maw manhattan distance). If a captor exists, every surviving unit in
   `colony.units` is migrated onto the captor's roster (`unit.colony_id = captor.
   colony_id`, `laboring_for = -1`, `health = CAPTURE_HEALTH`, `defiance = 0.0` — the
   `_try_capture` submission pattern (`:7321-7323`), a freshly calm thrall rather than
   one pre-loaded at `DEFIANCE_THRESHOLD`, list membership moved via `.remove()`/
   `.append()`) and
   `_kin_epoch` is bumped so `hostile()`'s cached kin-map re-reads the reassignment. If
   no living colony exists at all, survivors fall back to the corpse behavior (nothing to
   subjugate them to). Either way, `_deactivate_slot(cid)` is then called — the slot goes
   `pop_state = POP_DORMANT`; NO `pending_respawns` entry is scheduled. The slot does
   NOT rejoin the ordinary respawn spine; it only refills later via `_population_tick`'s
   fill-in/budding odds (§3), same as any other `DORMANT` slot.

### 4.2 Why succession doesn't corpse-loop (repeats §2's invariant, stated once more
in mechanism terms)

`_check_maw_deaths` treats a `SUCCESSION` colony as already-handled, not a fresh death
(`:8911-8912`). Without this, the aspirant — whose maw is dead but who is walking
around as a live unit — would be corpsed by the very next tick's death sweep.

### 4.3 The second reclamation path (undocumented before this revision)

There is a SECOND way a house avoids the ordinary cadet-fresh-arrival respawn, distinct
from live succession: inside `_respawn_colony` itself (`:9225-9254`), when the OLD slot
being refilled had a non-empty `house`, was not `DORMANT`, and its genome's loyalty
cleared `SPARTAN_LOYALTY` — even though NO live succession window ever opened (because
`_select_aspirant` found no surviving free unit at the moment of death) — the newly
constructed colony still inherits the old house's identity, tech, temperament, and gets
the same `SPARTAN_BOOST` treatment (`reclaimed = True`). This is the fallback for "the
whole house died in one blow, no heir was standing, but the bloodline's loyalty still
earns it a reclaimed line rather than a stranger's fresh house." Two distinct code paths
reach the chronicle's "RESTORED" event; `_check_maw_deaths` → `_begin_succession` →
`_molt_aspirant` (live, dramatic, a window) and `_respawn_colony`'s loyalty fork
(instant, no window, no aspirant unit). Both are gated identically
(`dynamic_population` + `SPARTAN_LOYALTY`) and produce the same `reclaimed = True`
outcome; they differ only in whether a free unit survived the wipe to carry the line
through the window.

### 4.4 New-fields audit (closed as of this revision)

Phases 2-5 introduced `colony.succession_until`, `unit.is_aspirant`, and
`colony.reclaimed`. Per §5's binding rule, every new per-colony field must be either a
`SLOT_SCRUB_SURFACES` row or a `SLOT_SCRUB_PRESERVE` entry — these three were neither
until this revision (POP-6 did not catch it because they are lazily created and no
fixture happened to instantiate them before scrubbing). Fixed in the same change that
wrote this spec section: `reclaimed` is now in `SLOT_SCRUB_PRESERVE` (category a2 — set
on the FRESH object at founding time, read once for the founding log line, never on the
OLD deactivated slot's object); `succession_until` is now in `SLOT_SCRUB_PRESERVE`
(category b2 — only ever read while `pop_state == SUCCESSION`, which implies not
`is_alive()`, so a stale value is inert). `is_aspirant` is a per-UNIT field, not
per-colony — it is out of `SLOT_SCRUB_SURFACES`' scope entirely (that registry only
covers colony/beast targets) and needs no scrub row because the unit carrying it is
removed wholesale by row 12 (`colony.units.clear()`) whenever the slot is scrubbed; the
flag cannot outlive the unit it's stamped on.

---

## 5. The slot-scrub contract (`_deactivate_slot`)

**Promoted from the original Phase-0 draft — this section is normative, not historical.**
As of this revision `_deactivate_slot` has its first live caller: `_fail_succession`
(§4.1 step 5, §2's SUCCESSION → DORMANT edge). The contract below is unchanged by
wiring it in — the first caller conforms to the contract as originally specified,
rather than the contract being loosened to fit the caller.

### 5.1 New method signature

```
class SandKingsSimulation:
    def _deactivate_slot(self, cid: int) -> None: ...
```

**Contract (Design-by-Contract):**
- **Require:** `cid` is a valid colony id present in `self.colonies`
  (`self._colony_by_id(cid) is not None`).
- **Guarantee:** on return, slot `cid` carries NO stale per-colony state anywhere in the
  sim — see the scrub inventory (§5.2). `self.colonies[index].pop_state == POP_DORMANT`.
  `not colony.is_alive()`; no colony's `overlord_of` contains `cid`; no colony has
  `tributary_to == cid`; no live `wage_contracts` entry names `cid`; no beast has
  `owner == cid`. The slot's `colony_id` (and thus its color + pheromone channel index)
  is preserved; the `Colony` object at the index is NOT replaced (refounding a fresh
  genome is `_found_colony`'s job, not this method's).
- **Maintain:** every OTHER slot's state (units, ownership, pheromones, relations,
  disposition) is untouched. `len(self.colonies)` unchanged; no id reassigned.
- **Assert:** `not (self.world.ownership == cid).any()`;
  `not self.pheromones.trails[:, :, :, cid, :].any()`; `not colony.is_alive()`;
  `not any(getattr(b, 'owner', -1) == cid for b in self._fauna())`;
  `not any(c['alive'] and (c['buyer_id'] == cid or c['seller_id'] == cid) for c in
  self._wage_contracts())`.

**Wiring decision (revised this pass): `_deactivate_slot` IS now wired, on exactly ONE
path.** The ordinary death→respawn spine (`_check_maw_deaths`'s corpse cascade) is
UNCHANGED — it still does its own split, not-a-pure-scrub teardown (ownership wipe +
pheromone zero + `clear_slot(cid)`, which deletes only OUTBOUND relations and
deliberately keeps INBOUND relations as the P12 folk-memory shadow, `politics.py:
115-141`; `_respawn_colony` then applies `apply_respawn_shadow(cid)` to dampen that
surviving inbound trust). Wiring a full `_deactivate_slot` scrub into THAT path would
still kill the P12 shadow and would still not be identity — that reasoning is
unchanged. But `_fail_succession`'s new DORMANT edge is a genuinely different
situation: the house is not getting a fresh cadet with a dampened-trust shadow, it is
being extinguished outright with no successor, so a full bidirectional scrub (no folk
memory to preserve, because there is no incoming respawn to shadow-dampen) is the
correct semantics — the "future flag-gated DORMANT transition" this section originally
deferred to has arrived.

### 5.2 Scrub inventory — the checklist

| # | Surface | Where it lives | Scrub op |
|---|---------|----------------|----------|
| 1 | Pheromone channel | `self.pheromones.trails[:,:,:,cid,:]` | zero it |
| 2 | Ownership voxels | `self.world.ownership == cid` | set to `-1` |
| 3 | Politics — outbound relations | `diplomacy.relations[(cid, *)]` | delete |
| 3b| Politics — inbound relations | `diplomacy.relations[(*, cid)]` | delete (FULL scrub; NO folk-memory shadow) |
| 4 | Politics — truces/allies/rejected | keys containing `cid` | delete |
| 5 | Politics — war targets | `war_target[cid]`; any `war_target[x]==cid` | pop / set `None` |
| 6 | Politics — betrayal / hegemon | `last_betrayal[cid]`; `hegemon` if `==cid` | pop; clear to `None` |
| 7 | Thralls held BY this slot | units in OTHER colonies with `laboring_for == cid` | `laboring_for=-1`, `defiance=0.0`, `wage_ratio=0.0` |
| 8 | Inbound gifts | units in OTHER colonies with `gift_to == cid` | `gift_to=-1` |
| 9 | Monitor state | `self.monitors[cid]` | pop |
| 10| Learner state | `self.learners[cid]` | pop |
| 11| Pending respawn | `self.pending_respawns[cid]` | pop |
| 12| This slot's own units | `colony.units` | clear |
| 13| Disposition | `favoritism`, `agitation`, `confidence` | reset `0.0/0.0/0.5` |
| 14| Kin cache | `self._kin_epoch` | bump |
| 15| Suzerain — cid's own vassalage | `tributary_to`, `overlord_of`, `overlord_grudge` | `-1`, `set()`, `0.0` |
| 16| Suzerain — reciprocal inbound links | other colonies' `overlord_of`/`tributary_to` pointing at cid | discard / reset. MUST run before 17. |
| 17| Suzerain — Pax epoch cache | `self._suzerain_epoch` | bump, AFTER 15/16 |
| 18| Repression memory | `subjugation_memory` | `0.0` |
| 19| Wage contracts naming cid | `self.wage_contracts` entries | close + refund escrow. MUST run before 12 and 23. |
| 20| Tamed beasts owned by cid | `self._fauna()` | `owner=-1`, `_starve=0` |
| 21| Madness | `madness`, `mad` | `0.0`, `False` |
| 22| Flood-refugee state | `refugee_until` | `0` |
| 23| Slot liveness | `colony.maw.alive` | `False`. MUST run after 19. |
| 24| Territory cache | `colony.territory` | `{colony.maw.position}` |
| 25| War flag | `colony.at_war` | `False` |

The machine-readable form is `SLOT_SCRUB_SURFACES` (`sandkings.py`, module scope). A
companion allowlist `SLOT_SCRUB_PRESERVE` names every per-colony field deliberately
left alone.

**§5.2.1 Binding rule (applies to every spec in this repo, not just this one):** any
spec that introduces new per-colony/per-unit/per-beast/sim-level id-keyed state MUST, in
the same change, either add a `SLOT_SCRUB_SURFACES` row + a `_deactivate_slot` op, or
add the field name to `SLOT_SCRUB_PRESERVE` with a one-line rationale here. POP-6
(`tests/test_population.py`) enforces this mechanically: it dirties every non-preserved
per-colony field and fails if any survives the scrub.

**Deliberately preserved / deferred (`SLOT_SCRUB_PRESERVE`):**
- **(a) Refounding replaces the object.** `colony_id`, `maw`, `genome`, `house`,
  `generation`, `founded_step`, `pop_state`, `techs`, `tech_xp`, `crafted`, `currency`,
  `honey`, `keeper_sentiment` — `_respawn_colony`/`_found_colony` construct a FRESH
  `Colony` and replace `self.colonies[index]`, so these never leak through the founding
  path. **Open follow-up, not a settled exemption:** a slot deactivated-then-reactivated
  WITHOUT going through `_respawn_colony` would carry `currency`/`honey` forward. No
  caller does that today; if one ever does, they become scrub rows.
- **(a2) Set on the fresh object at founding, read once.** `reclaimed` — see §4.4.
- **(b) `is_alive()`-gated, inert while dormant.** `farming`, `ore`, `ore_struck`,
  `keeper_fed_step`, `worshipped`, `breached`, `terminal_uses`, `memory_augment`,
  `_sentiment_wrath`, `last_victory_step`, `stage`, `revelation`, `_build_rotor`,
  `known_food`, `_last_settle_food` (SPEC_WAGES WG13) — every read site is behind an
  `is_alive()` check; once row 23 sets `maw.alive=False`, their stale value is never
  read for the whole dormant window.
- **(b2) `pop_state`-gated.** `succession_until` — see §4.4.
- `sim.house_grudges` is keyed by house NAME, not `colony_id` — a lineage property, not
  a slot property. POP-3's out-of-scope guard asserts it is left intact.
- The `Colony` object itself is not replaced and the genome is not re-rolled by this
  method — that is founding's job.

### 5.3 Pseudocode (rote-implementable; matches the shipped implementation)

```
def _deactivate_slot(self, cid: int) -> None:
    colony = self._colony_by_id(cid)
    assert colony is not None

    self.pheromones.trails[:, :, :, cid, :] = 0.0                          # (1)
    self.world.ownership[self.world.ownership == cid] = -1                 # (2)

    d = self._diplomacy()                                                  # (3-6)
    for (a, b) in list(d.relations.keys()):
        if a == cid or b == cid: del d.relations[(a, b)]
    for key in [k for k in d.truce_until if cid in k]: del d.truce_until[key]
    for key in [k for k in d.allied      if cid in k]: del d.allied[key]
    for key in [k for k in d.rejected_at if cid in k]: del d.rejected_at[key]
    d.war_target.pop(cid, None)
    for oid, target in list(d.war_target.items()):
        if target == cid: d.war_target[oid] = None
    d.last_betrayal.pop(cid, None)
    if d.hegemon == cid: d.hegemon = None

    for other in self.colonies:                                            # (7,8)
        if other.colony_id == cid: continue
        for unit in other.units:
            if getattr(unit, 'laboring_for', -1) == cid:
                unit.laboring_for = -1; unit.defiance = 0.0; unit.wage_ratio = 0.0
            if getattr(unit, 'gift_to', -1) == cid:
                unit.gift_to = -1

    self.monitors.pop(cid, None); self.learners.pop(cid, None)             # (9,10)
    self.pending_respawns.pop(cid, None)                                   # (11)

    colony.tributary_to = -1; colony.overlord_of = set()                   # (15)
    colony.overlord_grudge = 0.0
    for other in self.colonies:                                            # (16) BEFORE (17)
        if other.colony_id == cid: continue
        s = getattr(other, 'overlord_of', None)
        if s: s.discard(cid)
        if getattr(other, 'tributary_to', -1) == cid:
            other.tributary_to = -1; other.overlord_grudge = 0.0
    self._bump_suzerain_epoch()                                            # (17) AFTER 15/16

    colony.subjugation_memory = 0.0                                        # (18)

    for contract in list(self._wage_contracts()):                         # (19) BEFORE 12, 23
        if not contract['alive']: continue
        if contract['buyer_id'] != cid and contract['seller_id'] != cid: continue
        self._revert_labor(contract)
        buyer = self._colony_by_id(contract['buyer_id'])
        if buyer is not None and buyer.colony_id != cid and buyer.is_alive():
            buyer.currency = getattr(buyer, 'currency', 0.0) + contract['escrow']
        contract['escrow'] = 0.0; contract['alive'] = False

    for beast in self._fauna():                                            # (20)
        if getattr(beast, 'owner', -1) == cid:
            beast.owner = -1; beast._starve = 0

    colony.madness = 0.0; colony.mad = False; colony.refugee_until = 0     # (21,22)
    colony.units.clear()                                                   # (12)
    colony.favoritism = 0.0; colony.agitation = 0.0; colony.confidence = 0.5   # (13)
    colony.territory = {colony.maw.position}                               # (24)
    colony.at_war = False                                                  # (25)
    colony.maw.alive = False                                               # (23) AFTER 19

    colony.pop_state = POP_DORMANT
    self._kin_epoch = getattr(self, '_kin_epoch', 0) + 1                   # (14)

    assert not (self.world.ownership == cid).any()
    assert not self.pheromones.trails[:, :, :, cid, :].any()
    assert not colony.is_alive()
    assert not any(getattr(b, 'owner', -1) == cid for b in self._fauna())
    assert not any(c['alive'] and (c['buyer_id'] == cid or c['seller_id'] == cid)
                    for c in self._wage_contracts())
```

Order-sensitivity is load-bearing: (19) before (12) and (23); (17) after (15)/(16);
(23) after (19).

### 5.4 Save/load shim (pickle compatibility)

`step()`'s per-colony normalization loop (`sandkings.py:~1850-1864`) extends its
`(attr, default)` tuple list with `('pop_state', POP_ACTIVE)`, so pre-this-arc saves
(which lack the field) load as `POP_ACTIVE`.

**Compat contract:**
- **Require:** an unpickled `Colony` may lack `pop_state` — never read it without a
  default.
- **Guarantee:** after one `step()` normalization pass, every colony has
  `pop_state == POP_ACTIVE` (unless the pickle predates this arc AND was mid-succession,
  an edge case not supported — a resumed pre-arc pickle always resolves to `ACTIVE`).
  Any read outside the normalization site uses `getattr(colony, 'pop_state', POP_ACTIVE)`.
- **Guarantee (sim flag):** `dynamic_population` is read as `getattr(sim,
  'dynamic_population', DYNAMIC_POPULATION)`; old pickles (lacking the attr) resolve to
  `False`.
- **Maintain:** adding these fields does not change pickle-ability of any existing
  object (plain str/bool/int/set scalars throughout).

---

## 6. Phases 7-9 — shipped elsewhere (cross-referenced, not owned here)

- **Chronicle salience.** Founding, budding, molt/RESTORED, and extinguished events all
  emit `_log_event` calls that the chronicle scores for salience (SPEC_DYNASTIES) —
  no population-specific salience logic lives in this spec; the events are ordinary
  `_log_event` calls like any other drama.
- **Name-keyed kinship for buds.** A budded daughter inherits `parent.house` — the
  same-house grudge/kinship checks in `politics.hostile()` (SPEC_POLITICS D1 kin rule)
  apply to cadet/budded branches identically; no separate mechanism was added.
- **The flag flip itself.** Already covered by §0's D2 correction: there is no planned
  future flip-and-delete of the legacy respawn spine. Both paths are permanent.

---

## 7. Acceptance criteria (POP-*) — `tests/test_population.py`

`make_sim()` mirrors `tests/test_terrarium.py`'s pattern (seed 11, 40×30×12, 3 colonies
by default, `num_colonies` overridable). Each POP-* cites the clause it verifies.

### POP-1 — Identity (§0/flag-off). Load-bearing.
Legacy respawn contract (kill a maw → `_check_maw_deaths` → `_process_respawns` after
`RESPAWN_DELAY`) behaves exactly as `test_terrarium.py::test_maw_death_cascade_and_respawn`.
`getattr(sim, 'dynamic_population', None) is False`. Full battery remains green.

### POP-2 — `pop_state` field.
Fresh colony defaults `POP_ACTIVE`; getattr-guarded on a bare/old object and restored by
one `step()` normalization pass; pickle round-trip preserves it.

### POP-3 — Scrub choke point, original 14 surfaces. Permutation battery, P1-P3.
P1 (politics + ownership), P2 (thralls + gifts + pheromones), P3 (disposition +
monitors/learners + pending), plus the `house_grudges` out-of-scope guard. Each varies
entity/structure/values — not one seeded case.

### POP-4 — `MAX_COLONIES` cap.
`MAX_COLONIES == 8`; construction across `num_colonies ∈ {2, 4, 8}` succeeds. Known
limitation (not fixed here): `Colony.COLORS` has 4 entries, ids 4-7 reuse colors 0-3 —
a later-phase palette concern, not a construction failure.

### POP-5 — the 6-spec scrub extension (§5.2 rows 15-25). Permutation battery, P4.
A different target/colony-count/magnitudes than P1-P3. One vassal, one overlord, one
untouched bystander (negative control): suzerain/repression/madness/refugee state on
the target clears; the reciprocal vassal is freed and the epoch bumps; the bystander's
state is untouched. Two wage contracts (target as buyer and as seller) close and refund
escrow to surviving buyers. Two beasts: only the target-owned one goes feral.

### POP-6 — checklist-enforcement guard (§5.2.1).
Dirties every non-preserved per-colony field (generically by type, plus every registry
row stamped explicitly so lazily-created fields are covered), scrubs, asserts every
dirtied field returns to its declared value. Fails on a new field shipped with no scrub
row and no `SLOT_SCRUB_PRESERVE` entry. Known limitation (stated, not papered over):
only catches fields already materialized at dirty-time or covered by a registry row — a
brand-new lazily-created field no fixture instantiates slips through until its own row
is added. §5.2.1's rule is the actual enforcement; this test is the mechanical half.

### POP-7 — pool shape under a dynamic construction (NEW).
Construct with `dynamic_population=True`: `len(sim.colonies) == MAX_COLONIES`;
`sim.pheromones.trails.shape[3] == MAX_COLONIES`; the seed colonies are `ACTIVE`, the
rest `DORMANT` with `maw.alive == False`. POP-1's flag-OFF identity is untouched by this
test — it constructs at a NON-default flag value on purpose.

### POP-8 — fill-in fires below equilibrium and is floored (NEW).
With `active < EQUILIBRIUM_COLONIES` and a forced RNG roll under `chance`, a `DORMANT`
slot activates via `_found_colony`. With `active < MIN_ACTIVE_COLONIES`, the roll
threshold is provably 3× more permissive (assert the computed `chance` value, not just
the outcome, since a single random draw is not a reliable regression signal).

### POP-9 — budding fires only in the crowded band (NEW).
With `EQUILIBRIUM_COLONIES <= active < MAX_COLONIES` and a rich colony
(`food_stored >= BUD_FOOD`) present, budding debits the parent exactly `BUD_FOOD // 2`
and the daughter inherits `parent.house` and `generation == parent.generation + 1`.
Assert budding does NOT fire below `EQUILIBRIUM_COLONIES` (fill-in's band) or at
`MAX_COLONIES` (no slot to fill).

### POP-10 — succession happy path (NEW).
Kill a high-loyalty colony's maw with a free soldier surviving: `pop_state ==
SUCCESSION`, `succession_until` set, exactly a 2-unit honor guard plus the aspirant
survive from the free pool, subjugated siblings are retained (not corpsed). Advance
`step_count` to `succession_until` and tick: the aspirant molts, `pop_state == ACTIVE`,
`reclaimed == True`, `genome.loyalty`/`brain_hidden` scaled by `SPARTAN_BOOST`, same
`house`, `generation` incremented.

### POP-11 — succession failure path (REVISED this pass — Phase 10 subjugation).
Begin succession, then kill the aspirant mid-window (remove it from `colony.units`,
leaving only the honor guard). Tick `_succession_tick`: `_fail_succession` fires,
`pop_state == POP_DORMANT`, NO `pending_respawns[cid]` entry (the slot does NOT rejoin
the ordinary respawn spine — it only refills later via §3's fill-in/budding odds).
Battery, 3 cases:
- **With a live war target:** the fallen house's honor guard is migrated onto that
  rival's roster — `colony_id`/list membership moved, `laboring_for == -1`,
  `health == CAPTURE_HEALTH`, `defiance == 0.0`.
- **No war target, but another living colony exists:** the guard is migrated onto
  `_disposition_nearest`'s pick instead (same field/membership assertions).
- **No living colony exists at all:** the guard is corpsed (today's fallback
  behavior) rather than migrated; the slot still goes `POP_DORMANT` with no
  `pending_respawns` entry.

### POP-12 — the death-loop-skip regression (pins §2's correctness invariant).
Begin succession for a colony, then call `_check_maw_deaths` directly (not through
`step()`) for several consecutive calls: the colony's units are NOT re-corpsed and
`pending_respawns` never gains an entry for it while `pop_state == SUCCESSION`. This is
the exact bug the decision record's build log names — regression-pin it directly rather
than relying on POP-10/11's end-to-end path to catch a reintroduction.

### POP-13 — succession entry is no longer loyalty-gated (NEW, Phase 10).
Kill a LOW-loyalty colony's maw (`genome.loyalty < SPARTAN_LOYALTY`) with a free unit
surviving: `pop_state == SUCCESSION` fires anyway (the attempt is no longer restricted
to high-loyalty houses) and no `pending_respawns` entry is scheduled for it. Battery
varies the loyalty value, the surviving unit's type, and the free-unit count across 3
cases, to prove the entry gate was genuinely dropped rather than just relabeled.

---

## 8. Enumerated edits (for the implementer; historical — already shipped)

All in `sandkings.py` unless noted.

1. Module constants (§1.1 table, verbatim) — after `RESPAWN_FOOD`.
2. Sim flag (`self.dynamic_population = ...`) in `SandKingsSimulation.__init__`.
3. `colony.pop_state = POP_ACTIVE` in `Colony.__init__`.
4. Save shim: extend the normalization tuple list with `('pop_state', POP_ACTIVE)`.
5. `_deactivate_slot` (§5.3 pseudocode) — defined, never wired to a call site.
6. `tests/test_population.py`: POP-1..POP-4.
7. Scrub registry (2026-07-25): module-scope `SLOT_SCRUB_SURFACES` +
   `SLOT_SCRUB_PRESERVE` (§5.2).
8. Scrub rows 15-25 (§5.2/§5.3) + three new closing asserts.
9. `tests/test_population.py`: POP-5, POP-6.
10. `_pad_dormant_slots`, `_found_colony`, `_population_tick` (Phase 6 breathing, §1.2/§3).
11. `_select_aspirant`, `_begin_succession`, `_succession_tick`, `_molt_aspirant`,
    `_fail_succession`, and the `_respawn_colony` loyalty fork (Phases 2-5 succession, §4).
12. `_check_maw_deaths`'s `SUCCESSION`/`DORMANT` skip (§2's correctness invariant).
13. `reclaimed` and `succession_until` added to `SLOT_SCRUB_PRESERVE` (2026-07-25, §4.4).
14. `tests/test_population.py`: POP-9..POP-12 outlined in §7; POP-10 and POP-12 test
    bodies written this revision (2026-07-26, Phase 10).
15. Phase 10 (2026-07-26): succession entry loyalty gate dropped (§4 revision);
    `_fail_succession` rewritten to subjugate survivors to a living rival and wire
    `_deactivate_slot` → `POP_DORMANT` instead of corpsing + guaranteed
    `pending_respawns` (§2/§4.1/§5 revisions); `tests/test_population.py`: POP-11
    (revised) + POP-13 (new) test bodies written.

**No edits to** `_check_maw_deaths`'s core death-and-loot logic (only the skip guard was
added), `politics.py`, or `num_colonies` resolution beyond what §1.2 describes.

---

## Appendix A — Phase 0: inert scaffolding (historical; superseded by §1-§8 above)

This section is the ORIGINAL Phase-0 design record, preserved for history. It describes
scaffolding-only behavior that predates Phases 1-6 shipping. **Do not treat anything in
this appendix as current runtime behavior** — read §1-§8 above for that.

### A.0 What Phase 0 delivered (and explicitly did not)

**Delivered (all inert at the flag-off default, at the time):**
1. `MAX_COLONIES = 8` — the fixed slot-pool cap.
2. A default-off flag `dynamic_population` (module constant + sim instance attr).
3. A per-colony lifecycle field `colony.pop_state ∈ {ACTIVE, SUCCESSION, DORMANT}`,
   default `ACTIVE`, getattr-guarded + pickled, inert in Phase 0.
4. The slot-scrub choke point `_deactivate_slot(self, cid)` — defined and tested, but
   unwired at the flag-off default.
5. Save/load compatibility for the new fields.

**Did NOT (deferred to Phases 1-9, since shipped — see §1-§6 above):**
- Did not change `num_colonies` resolution.
- Did not add or fire any `DORMANT`/`SUCCESSION`/founding transition.
- Did not touch madness, succession, founding, or the respawn spine's runtime behavior.
- Did not flip `dynamic_population` to `True` anywhere.

### A.1 Two merge-debris claims from the original tasking, checked and FALSE

1. *Claim:* duplicate `pending_respawns` init. **FALSE** — exactly one initialization
   existed at spec time. No dedup was needed.
2. *Claim:* duplicate `record_event('respawn')` lines. **FALSE** — no `record_event`
   symbol ever existed repo-wide; drama was and is logged via `_log_event`, and the two
   respawn-related calls that exist are distinct events (death vs. arrival) in different
   methods, not duplicates.

### A.2 Other original-tasking anchors that were inaccurate against the code

- `COLOR_PAIRS` — cited as a respawn anchor; never existed. The palette is
  `Colony.COLORS` (4 entries).
- `bound_to` — cited as a thrall link field; never existed. The real fields are
  `SandKing.laboring_for` (thrall) and `SandKing.gift_to` (envoy).

### A.3 Identity-at-neutral guarantee (still load-bearing today — restated in §0 above)

With `dynamic_population == False` (the module default), a full sim run remains
byte-identical to the pre-this-arc build: no new RNG draw from the constant/field
additions themselves; no control-flow branch keys on the flag or `pop_state` in the
inert paths; the legacy spine is untouched; `_deactivate_slot` is never called at the
default; the full battery stays green. This guarantee is not Phase-0-specific — it is
the standing contract every phase since has preserved (POP-1 tests it directly).
