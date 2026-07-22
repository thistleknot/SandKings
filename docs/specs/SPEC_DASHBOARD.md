# SPEC: The Keeper's Console (Round 9) — DB1–DB9

Intent: a human-facing web view of the terrarium — "the biodome
supported by proper technology" — that delivers real interaction
WITHOUT the safety hazards of Round 8's rejected code-exec/internet
path. The console READS the sim and INJECTS keeper verbs; the sim
never reaches the shell, a socket, or the internet.

## DB1 — Safety boundary (binding, tested)
- FastAPI app; served by uvicorn bound to `127.0.0.1` ONLY (never
  0.0.0.0) — a garage terminal, not a public server.
- The sim stays a pure function of its own state. The dashboard has
  exactly two effects on it: (a) READ a JSON/PNG snapshot, (b) call
  the EXISTING `keeper_*` sim methods. No endpoint executes arbitrary
  code, evaluates strings, touches the filesystem beyond the optional
  checkpoint, or makes any outbound request.
- No external frontend resources: all HTML/CSS/JS is inlined and
  served from the app; a strict `Content-Security-Policy: default-src
  'self'` header is set. No CDN, no fonts, no telemetry.

## DB2 — The runner (threading)
`TerrariumRunner` owns the sim and a background stepping thread. A
single `threading.Lock` guards every sim touch. The thread loops:
acquire lock -> `sim.step()` -> release -> sleep to hit target sps;
`paused` skips the step. Keeper endpoints acquire the same lock and
call sim methods directly (the calls are O(1)-ish; no queue needed).

## DB3 — State endpoint (`GET /api/state`)
Returns a JSON snapshot (pure function `build_state(sim)`):
- header: step, year, season name, dole %, drought flag, target sps,
  paused, active weather list.
- colonies[]: id, house label (D1), epithet, alive, keeper attitude
  (none/reverent/wrathful), population by caste, food, maw HP %,
  mood (colony_thought), at_war, generation, worshipped, breached,
  and utterance (compose_utterance of a representative unit, "" if
  not breached).
- saga[]: recent chronicle rows at salience >= 4 (house-substituted).
- events[]: the recent event feed lines.
- keeper: auto flag, gifts_given, whether a gift is on the ground.

## DB4 — Frame endpoint (`GET /api/frame.png`)
`render_frame_png(sim, scale)` — a top-down PNG built with numpy +
PIL (NO pygame dependency; the dashboard must import cleanly without
a display). First-non-air column scan -> palette LUT (mirrors the
glyph palette), owned surface tinted by colony color, then overlays:
units (colony color), maws (yellow, larger), beasts (violet),
carvings (gold), fire (orange), flood cells (blue). Nearest-neighbor
upscaled to ~`scale` px wide. Returned as `image/png`.

## DB5 — Keeper endpoints (inputs only)
POST, each acquiring the lock and calling the matching sim method,
returning the fresh state:
- `/api/keeper/food` {x,y} -> keeper_drop_food (clamped to bounds)
- `/api/keeper/release` {species in the garage set} -> keeper_release
- `/api/keeper/cat` -> keeper_release_cat
- `/api/keeper/gift` -> keeper_gift
- `/api/keeper/drought` {on: bool} -> keeper_drought
- `/api/keeper/speak` {colony_id} -> keeper_speak on a representative
  unit (404-safe: no-op if the colony has no units)
- `/api/control` {paused?, sps?} -> pacing
Any keeper POST sets `sim.keeper_auto = False` (the human has taken
the wand), mirroring the viewer.

## DB6 — The frontend (design-led)
One inlined single-page app, "THE KEEPER'S CONSOLE", polling
`/api/state` at ~2 Hz and refreshing the frame image. Design
principles are first-class here:
- IDENTITY: a garage-biodome control terminal. Dark, warm-sand and
  glass-green accents, one committed dark theme (a console in a dark
  garage is a deliberate single-theme choice).
- HIERARCHY: header (year/season/weather/drought) -> main split of
  [living terrarium image | House rail] -> the Saga ticker -> a
  sticky Keeper console bar grouped by intent (Bounty / Creatures /
  Wrath / Gifts).
- TYPE & RHYTHM: a monospace system stack (roguelike DNA), a small
  modular type scale, consistent 8px spacing rhythm, restrained
  color used only to encode meaning (attitude dot: gold reverent /
  red wrathful / grey none; breach badge; war mark).
- HOUSE CARDS: name + epithet, attitude dot, pop/food/mood, and for
  breached houses the utterance in quotes with a "speak" affordance.
  Selecting a card reveals a message box that POSTs to speak.
- LIVING MAP: clicking the terrarium image drops food at that world
  cell (pixel -> world via known dims). Fire/flood/drought read at a
  glance.
- RESPONSIVE, no horizontal body scroll; the rail wraps under the map
  on narrow viewports.
- FEEDBACK: the event feed streams; keeper actions flash a toast.

## DB7 — Launch
`python dashboard.py [--persist path] [--sps N] [--port P]` starts
the runner and uvicorn on 127.0.0.1. Per the server-start rule, the
CLI prints the URL and the process is meant to be launched detached /
in its own shell (never inline in an agent thread). Import of
`dashboard` MUST NOT start a server (guarded by `__main__`).

## DB8 — Acceptance
tests/test_dashboard.py (FastAPI TestClient, no real socket):
`/api/state` shape and safety (pure, no sim mutation on GET);
`/api/frame.png` returns a valid PNG without pygame; each keeper
endpoint invokes its sim method and disarms auto; speak is 404-safe;
the app sets the CSP header and binds localhost in the launch path;
no endpoint imports subprocess/socket/eval. build_state and
render_frame_png are pure and importable headless.

## DB9 — Economy runtime toggle (`POST /api/keeper/economy`) — EC1–EC3
Intent: the bargain/wage economy ships OFF (byte-identical regression
battery). Before this section the ONLY way to enable it was the
`--bargain` launch flag, so the console renders "Economy — off —" with
no control. DB9 adds a runtime toggle that flips the SAME gates
`--bargain` flips, at runtime, in both directions.

### DB9.1 — What `--bargain` sets (ground truth, sandkings.py:7136-7140)
The `--bargain` handler sets EXACTLY these four, no more:
```
sandkings.BARGAIN_ENABLED = True                    # module global (default False, :387)
sandkings.WAGE_ENABLED    = True                    # module global (default False, :352)
sandkings.CAPTURE_CHANCE  = BARGAIN_CAPTURE_CHANCE  # = 0.4 (default 0.0, :333/:388)
sim.bargain_enabled       = True                    # sim instance flag
```
OFF is the module-default triple plus the cleared sim flag:
`BARGAIN_ENABLED=False`, `WAGE_ENABLED=False`, `CAPTURE_CHANCE=0.0`,
`sim.bargain_enabled=False`.
- Require: toggle-ON sets the ON list verbatim; toggle-OFF restores the
  OFF triple and clears the sim flag.
- Maintain: module globals are mutated via attribute assignment on the
  imported module object (`import sandkings; sandkings.X = ...`) — NOT a
  local `from sandkings import X` rebind, which leaves the real module
  global untouched and would silently no-op the gate.
- Assert (OFF): restore `CAPTURE_CHANCE = 0.0` and `WAGE_ENABLED = False`
  by VALUE, not by deleting the attribute — other systems read these
  live globals; a missing attribute is a different failure than the OFF
  value.

### DB9.2 — Why the toggle alone lights the panel (no new state key)
`build_state` computes
`economy_on = bool(getattr(sim,'bargain_enabled',False)) or WAGE_ENABLED`
(dashboard.py:160) and re-imports `from sandkings import WAGE_ENABLED`
FRESH on every call (dashboard.py:65). Therefore:
- Setting `sim.bargain_enabled=True` alone flips `economy_on` True on the
  next state (short-circuit left operand).
- Setting `sandkings.WAGE_ENABLED=True` is also picked up (no stale
  binding), keeping `economy_on` parity with the `--bargain` launch.
The existing `economy_on` key already gates the client Economy panel
(dashboard.py:839) between "— off —" and the bargains/contracts render.
Guarantee: no change to `build_state`, no new state key.

### DB9.3 — The endpoint (mirror DB5 keeper POSTs, dashboard.py:448-494)
- Body model, beside the other `*Body` classes (dashboard.py:356-403):
  ```
  class EconomyBody(BaseModel):
      on: bool
  ```
  Explicit idempotent SET (`{on: true|false}`), NOT a blind server-side
  flip — the client sends the intended state, so double-clicks and
  reconnects converge instead of racing to the opposite state.
- Handler, beside gift/opendoor/drought:
  ```
  @app.post("/api/keeper/economy")
  def economy(body: EconomyBody):
      import sandkings
      with runner.lock:
          if body.on:
              sandkings.BARGAIN_ENABLED = True
              sandkings.WAGE_ENABLED    = True
              sandkings.CAPTURE_CHANCE  = sandkings.BARGAIN_CAPTURE_CHANCE
              runner.sim.bargain_enabled = True
          else:
              sandkings.BARGAIN_ENABLED = False
              sandkings.WAGE_ENABLED    = False
              sandkings.CAPTURE_CHANCE  = 0.0
              runner.sim.bargain_enabled = False
          return build_state(runner.sim)
  ```
- `_disarm_auto()`: DO NOT call it here — deliberate divergence from the
  other keeper POSTs. Rationale: `_disarm_auto` encodes "the human took
  the wand" over keeper WELFARE automation (food/gift/door/drought are
  direct hand interventions on colony fate). The economy toggle is a
  world-RULE mode switch orthogonal to welfare; its launch-flag
  equivalent (`--bargain`, sandkings.py:7136-7143) never touches
  `keeper_auto`. Silently disarming auto-keeper because the operator
  enabled wages would be a surprising side effect. The parent asked this
  be stated explicitly: choice = no disarm.

### DB9.4 — The button + JS (mirror droughtBtn, dashboard.py:718/754/786)
- Action-bar button near the Panel group (dashboard.py:726-730),
  state-driven label, initial text "Economy: Off":
  ```
  <button class="act" id="econBtn" onclick="toggleEconomy()">Economy: Off</button>
  ```
- JS helper beside `toggleDrought` (dashboard.py:754); sends the OPPOSITE
  of the server's current truth, guarding a null first-render state:
  ```
  function toggleEconomy(){post('/api/keeper/economy',{on:!(state&&state.economy_on)});}
  ```
- In `render()` beside the droughtBtn line (dashboard.py:786), reflect
  server state (NOT a client latch), so a reconnecting client shows the
  real economy state:
  ```
  document.getElementById('econBtn').textContent=
    (state.economy_on?'Economy: On':'Economy: Off');
  ```

## DB9 Acceptance — EC1–EC3 (tests/test_dashboard.py, TestClient)
Mirror the existing keeper-endpoint TestClient idioms (POST JSON, assert
200 + returned-state shape). `import sandkings` in the test to read/write
the module gates directly.

- EC1 — set/clear round-trip.
  `POST /api/keeper/economy {"on": true}` -> 200; returned state
  `economy_on is True`; `runner.sim.bargain_enabled is True`;
  `sandkings.BARGAIN_ENABLED is True`; `sandkings.WAGE_ENABLED is True`;
  `sandkings.CAPTURE_CHANCE == sandkings.BARGAIN_CAPTURE_CHANCE` (0.4).
  Then `{"on": false}` -> 200; `economy_on is False`;
  `sim.bargain_enabled is False`; `BARGAIN_ENABLED` and `WAGE_ENABLED`
  both `False`; `CAPTURE_CHANCE == 0.0`.
- EC2 — idempotent set. `{"on": true}` twice -> both 200, no error,
  final `economy_on is True` (explicit set, not a flip, so a repeat
  converges rather than toggling back off).
- EC3 — state hygiene (MANDATORY, single-process battery). These are
  MODULE globals; a test that flips them ON and leaks the ON values
  poisons every sibling suite that assumes the OFF default (same class of
  bug as the SPEC_FIT_CONSTANTS state-hygiene lesson). The test MUST
  snapshot `sandkings.BARGAIN_ENABLED`, `sandkings.WAGE_ENABLED`,
  `sandkings.CAPTURE_CHANCE`, and `sim.bargain_enabled` at entry and
  restore all four in a `finally` (or a fixture teardown) regardless of
  assertion outcome. Assert the OFF path restores the exact OFF triple
  (`0.0`, `False`, `False`) so no leak survives even on the happy path.

## DB10 — Web-native tile renderer + direct interaction — DB10.1–DB10.4

Intent (keeper): the browser felt like "the matrix / fonts," removed from the game. Root cause — the
page never rendered tiles; it built DOM cards from `/api/state` or mirrored a PNG *screenshot* of the
desktop pygame window (`/api/glyph.png`, 1200 ms). DB10 gives the browser its OWN renderer and
click/drag terrain interaction, so the game lives in one web interface.

### DB10.1 — Grid endpoint (`GET /api/grid`, `build_grid(sim)`)
A compact top-down surface grid as INTEGERS, not RGB (the client blits sprites itself). Pure read under
the lock. Payload: `{w, h, cell:[..], owner:[..], ents:[{x,y,key,owner}], colors:{id:[r,g,b]}, step}`.
`cell`/`owner` are row-major by x (`index = x*h + y`): `cell` = the top non-air `VoxelType` per column
(vectorized `argmax`/`take_along_axis`, no per-cell Python loop), `owner` = the colony owning that top
voxel (-1 unowned). `ents` overlays maws/units/beasts at their surface (x,y) with a sprite `key`
(`"maw"`, the lowercased unit-type, or `"beast:<species>"`). Guarantee: pure, no mutation, importable
headless (no pygame).

### DB10.2 — The browser tile renderer (canvas)
`CONSOLE_HTML` gains a `<canvas id="map">`. Each 500 ms `pollGrid()` reads `/api/grid` and `drawGrid()`
blits each cell from a **CC0 pixel atlas** (Kenney Roguelike/RPG pack, `roguelikeSheet_transparent.png`,
968×526, 16×16 tiles, 1px margin → stride 17), tints by owner `colors` (translucent), then draws entity
glyphs on top. This RETIRES the PNG mirror as the primary view (the "Mirror View" button stays as a
legacy desktop peek). The atlas is stored at `sim/assets/roguelike_atlas.png` (+ its CC0 `LICENSE.txt`),
loaded once at import (`ATLAS_PNG`), and served from **`self`** at `GET /api/atlas.png` (the DB1 CSP
`img-src 'self'` admits it). **Sprite source stays agnostic:** `ATLAS_TILE` maps each `VoxelType` → a
`[col,row]` on the sheet; entities (Kenney's characters live in a separate pack and read poorly at ~10 px
anyway) use emoji `UNIT_EMOJI`/`BEAST_EMOJI`; and if the atlas asset is ABSENT (204) or still loading the
renderer falls back to emoji/`TERRAIN_FILL` — still web-native, zero-asset. Tiles draw at native 16 px
with `imageSmoothingEnabled=false` (crisp, no blur); the canvas is CSS-scaled to the map column.

### DB10.3 — Tabs
The body is split into `Terrarium` (map + tool palette + House rail), `Saga`, and `Keeper's Hand` (the
console bar), toggled by a tab bar (`showTab`). Pure front-end reorg of existing elements — one web
interface with tabs.

### DB10.4 — Direct interaction (click-to-place, paint-drag, topple)
A tool palette selects what a canvas click drops at that cell; `cellFromEvent` maps client px → world
(x,y) via the drawn cell size. `mousedown` places once; `mousemove` while `painting` places along the
drag path (throttled ~120 ms, de-duped per cell) — a *swath*, not one cell. Tools route to existing
coordinate endpoints (`food`/`seed`/`water`/`ignite`/`release`) plus:
- **`keeper_release(species, x, y)`** — optional coords added; with them the pack rains on the clicked
  cell (jittered) instead of a random edge. `SpeciesBody`/`/api/keeper/release` pass them through.
- **`keeper_topple(x, y)` + `POST /api/keeper/topple {x,y}`** — the terrain edit. Everything standing
  above the 8-neighbour ground baseline at (x,y) is swept to AIR and disowned; STONE/GLASS/WATER are
  never destroyed; gravity settles the remainder. **DERIVED knock floor** (no authored height): the
  flatten depth is the MEDIAN terrain height of the neighbourhood, so a lone spire falls far while flat
  ground barely changes — the structure's own prominence sets the depth. No-op when `_hand_stayed()`;
  disarms `keeper_auto`.

### DB10 Acceptance — tests/test_web_interact.py (headless, no pygame/server)
`build_grid` returns `w*h` flat arrays of valid voxel/owner ints + in-bounds entities; `keeper_topple`
flattens a raised owned column while an adjacent natural column is untouched, spares STONE/GLASS, and is
a no-op with a stayed hand; `keeper_release(species,x,y)` spawns the pack near the cell, not the edge.
(A TestClient smoke additionally confirms `GET /` carries the canvas + tabs and the new POSTs return
200.) The whole subsystem is web-only/opt-in-keeper-action → the byte-identical battery is unaffected.

## DB13 — Miniature Minecraft: the isometric voxel world — DB13.1–DB13.5

Intent (keeper): "it's starting to look like minecraft, in fact THATS THE AIM … a miniature version of
minecraft with tilesets." DB13 turns the DB11 iso view into a playable Minecraft-style voxel world.

### DB13.1 — The Minecraft look
- **Flush 1.0 cubes** (`isoBox`) — a continuous solid mass, not spaced dice.
- **Fake ambient occlusion** — per-face brightness baked into the cube's vertex colours by normal (top
  1.0, N/S 0.8, E/W 0.62, bottom 0.45; `material.vertexColors=true`), so final pixel = CC0 tile ×
  face-shade × owner tint. This is what makes flat cubes read as lit blocks; needs no new art.
- **Sky + fog** — a soft day-sky gradient `CanvasTexture` background + matching `THREE.Fog`.
- Textures remain the DB10 CC0 atlas (`isoMat`, same tile all six faces — fine for a top-down sheet).

### DB13.2 — Translucent default + Solid/X-ray toggle
Translucent (opacity 0.55, `depthWrite:false`) stays the DEFAULT (the keeper's pick — keeps the "see
everything at once" x-ray). A `Solid / X-ray` button (`isoToggleSolid`) flips every material to
opacity 1.0 / `depthWrite:true` and back by clearing the `ISO.mats` cache and re-running `isoBuild`.

### DB13.3 — 3D depth-peel
`build_voxels(sim, zmax)` peels the top layers (only `z <= zmax`, re-culled against the cut) exactly as
`build_grid` does for 2D; `GET /api/voxels?zmax=` + an iso z-slider strip-mine down to the tunnels while
opaque. Entities above the cut are dropped.

### DB13.4 — The break/place loop (per-voxel keeper primitives)
Two new sim verbs (`sandkings.py`, guarded like `keeper_topple`):
- `keeper_break_block(x,y,z)` → set the voxel AIR + disown + gravity-settle. **Require:** in-bounds,
  hand not stayed. **Guarantee:** STONE (bedrock) and GLASS (tank) are never broken; nothing else in the
  tick changes. Returns True on removal.
- `keeper_place_block(x,y,z,kind)` → set an AIR voxel to a whitelisted inert block
  (`KEEPER_BLOCKS` = sand/stone/wall/wood/castle/water). **Require:** in-bounds, AIR target, `kind` on the
  whitelist, hand not stayed. **Guarantee:** never overwrites a filled cell; owner set to −1.
- Endpoints `POST /api/keeper/break {x,y,z}` and `POST /api/keeper/place {x,y,z,kind}` (mirror `topple`).

**3D picking:** each solid `InstancedMesh` stores `userData.vox[instanceId] = [x,y,z]`; a `Raycaster` on
`ISO.solidGroup` (click, not drag) returns `{instanceId, face}`. Break = the picked voxel; Place = the
voxel plus the face normal mapped back to voxel axes (scene X=x, Y=z, Z=y). A 3D tool palette
(Look/Break/Sand/Stone/Wall/Water) plus the Solid toggle drives it; a successful POST triggers an
immediate `isoPoll`.

### DB13.5 — Live LLM Saga in the web console (DB12)
The web server now starts a `saga_cast.CasterThread` (default `qwen3.5-oc:4b`, 25 s interval) narrating
each age into `sim._llm_saga`; `build_state` exposes it as `saga_llm` and the Saga tab renders the LLM
prose above the event chronicle. Fail-soft: no Ollama → empty feed, game unaffected.

### DB13 Acceptance — tests/test_web_interact.py (headless) + live check
`build_voxels(zmax)` peels (strictly fewer voxels, none above the cut); `keeper_break_block` clears a
soft voxel and spares STONE/GLASS; `keeper_place_block` fills AIR only and honours the whitelist; both
no-op with a stayed hand. Live (Playwright): the Iso tab renders lit flush blocks under a sky, the
Solid/X-ray toggle and z-slider work, and a click in Break mode POSTs `/api/keeper/break` (200) that
removes the picked block on the next poll. Web-only + keeper actions → the battery stays byte-identical.

## DB14 — Surface mode (heightmap skin)

Intent (keeper): "JUST the top level — this will allow a better view from the side." The full exposed-face
shell stacks tall and walls off the interior from a side angle. `build_voxels(sim, surface=True)` instead
emits **one block per column at its own height** — the top non-air voxel — a one-block-thick heightmap
skin (~w·h cubes) that reads as a Minecraft *landscape surface* from the isometric side view. Exposed via
`GET /api/voxels?surface=1` and a **Surface / Full** toggle in the iso tools (`isoToggleSurface`);
composes with the `zmax` depth-peel. Full (exposed shell) remains the default; Surface is one click away.

**Acceptance (DB14, tests/test_web_interact.py):** `surface=True` emits ≤ w·h blocks, strictly fewer than
Full, one per column, with heights that vary (follows the relief, not a flat slab).

## DB15 — Flat translucent tile-planes (the real ask; supersedes DB13's opaque cubes)

Intent (keeper, verbatim): "the cubes are invisible, only the surface has an image, and everything that
is solid is translucent … everything should be translucent to some degree. This way I can see
aggregation through tunnels properly, else surface would block what's underneath." — i.e. NOT solid
cubes. The DB13 opaque Minecraft-cube look (flush cubes, fake-AO vertex shading, Solid/X-ray toggle) was
a misread and is **removed**.

The voxel is now an **invisible cube carrying a single flat horizontal tile at its top** (`isoTile` — a
unit `PlaneGeometry` rotated to face up), rendered **unlit, translucent** (`MeshBasicMaterial`,
opacity ~0.5, `depthWrite:false`, `DoubleSide`) with the CC0 tile as its map. Stacked across z, the
translucent tiles blend so density/aggregation and tunnels read *through* the surface. Life (maws/units/
beasts) stays as opaque markers so it's visible inside the translucent terrain.

**Data:** `build_voxels(sim, volume=True)` emits EVERY solid voxel (no exposed-face cull) so every layer
has a tile; `GET /api/voxels?volume=1` is the iso default. The **Surface only** toggle
(`?surface=1`, DB14) drops to just the top tile per column; the `zmax` peel still slices. The old
Solid/X-ray toggle is gone (everything is translucent by design).

**Acceptance (DB15, tests/test_web_interact.py):** `volume=True` emits strictly more voxels than the
exposed shell and than the surface skin (every solid layer present).

## Status / Reconciliation
- Drafted + implemented 2026-07-09 (same session). Delta:
  - build_state coerces every numeric field to native Python
    (int/float/str) - numpy scalars creep into maw.food_stored etc.
    once the sim advances and FastAPI's JSONResponse cannot serialize
    np.float32. Caught at live-server probe, not by the step-0
    TestClient; the DB8 tests now step ~120 and json.dumps the state
    to lock it in.
  - DB8 soak/probe: PASSED - live uvicorn on 127.0.0.1 serves the
    console page (10KB), /api/state (house-named JSON), and
    /api/frame.png (valid PNG); keeper POSTs mutate + disarm auto.
    13/13 test suites green incl. tests/test_dashboard.py (9).
  - Deps: fastapi, uvicorn, pillow (numpy already present). No pygame.
- DB9 drafted 2026-07-11. Economy runtime toggle mirrors the exact
  `--bargain` set-list (sandkings.py:7136-7140). NOT yet implemented —
  awaiting haiku_worker. Notable design calls: (a) `{on: bool}` idempotent
  set over blind flip; (b) NO `_disarm_auto` (economy is a world-rule
  switch, not a welfare wand); (c) OFF restores CAPTURE_CHANCE=0.0 by
  value; (d) EC3 finally-restore is mandatory to protect the shared
  single-process test battery.
- DB10 drafted + implemented 2026-07-20. Web-native canvas tile renderer
  (`/api/grid` + `build_grid`), tabs, tool palette, click/drag placement,
  `keeper_topple` terrain edit + coordinate `keeper_release`. Validated
  tests/test_web_interact.py (5) + TestClient smoke; full battery 90/0.
- DB10 atlas landed 2026-07-21. The CC0 Kenney Roguelike/RPG spritesheet is
  now embedded (`sim/assets/roguelike_atlas.png`, 94 KB, CC0 1.0) and served
  from `self` at `/api/atlas.png`; `ATLAS_TILE` maps every VoxelType to a
  sheet cell, terrain renders as real pixel art (crisp, native 16 px),
  entities stay emoji, emoji fallback preserved. Live-verified via Playwright
  (textured desert: sand/stone strata/cactus/structures render + tint).
