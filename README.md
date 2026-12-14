# Sand Kings — a quasi-sentient ASCII terrarium

> *"[quasi] sentient life operating inside my computer within the terrarium."*

Sand Kings is a perpetual, Dwarf-Fortress-styled artificial-life terrarium. Insectoid colonies —
each ruled by a stationary **maw** (queen) — tunnel, farm, fight, trade, and *learn* inside a glass
tank you tend as the keeper. It was bootstrapped from **DRQ** (Sakana AI's *Digital Red Queen*, this
repo's parent — the original paper/README is preserved in [docs/DRQ_UPSTREAM.md](docs/DRQ_UPSTREAM.md)):
DRQ's self-play / red-queen dynamics became the colonies' adversarial neuroevolution, and *"the epic
rounds added the other half of RL — value learning within a lifetime."* It has since grown into its own
game. The fiction is George R.R. Martin's **"Sandkings"** novella; the lineage (SimAnt, Dwarf Fortress,
NetHack, The Sims, SimCity, Factorio, Neopets, Game of Thrones, Sutton & Barto, Axelrod/Ostrom, …) is
mapped mechanic-by-mechanic in [INSPIRATIONS.md](INSPIRATIONS.md).

![The live terrarium — glyph view with the HUD](docs/img/terrarium.png)

*A live tank: four houses tunnel and war around the oasis pond (fish darting, `<o>`); the sky beyond the
glass burns with signs the maws are learning to read (`∞`), a siege tower (`⊓`) rolls on a rival maw, a
poison cloud (`§`) drifts, and a gold-marked soothsayer (`Ω`) walks among the swarm. Press `R` for the
[sprite-tile look](docs/img/terrarium_tiles.png).*

---

## Six lenses on the tank

Sand Kings is one simulation wearing six hats at once. None of these is flavour text — each is a
mechanic, and the spec that owns it is named. If you read nothing else, read this.

**1 · The ant farm, and the boy with the magnifying glass.** The base metaphor is literal: a glass
tank in a garage, colonies ruled by a stationary **maw**, and *you* — the keeper — are less a player
than a weather system with a personality. [`SPEC_KEEPER`](docs/specs/SPEC_KEEPER.md) gives you hands.
Scatter food. Open a drought. Release things into the tank: crickets (food with legs), ants (a raiding
column that steals your surface food), and the **cat** — 400 hp, keeper-only, never in the random
rolls. *"Something enormous pads across the sand..."* The cruelty is specified: food grace is
deliberately **local**, so you can play favourites, starve one house beside a fed one, and watch what
that does to the politics.

**2 · The Truman Show — theology bootstrapped from meteorology.** A colony that has never escaped the
tank *cannot have opinions about you*. It can only have opinions about weather.
[`SPEC_AWARENESS`](docs/specs/SPEC_AWARENESS.md) freezes all keeper-directed feeling behind one flag:
pre-breach, a colony carves ☀ bounty / ☁ lean / ☈ dread — moods about unexplained forces. There is no
god yet, only fortune. The one true breakout is not brute force; it takes **terminal mastery**, sixteen
commands typed into a Raspberry Pi past the glass. At that instant two things fire together:
**revelation** — it now knows a Being exists, and its opening stance toward you is *seeded from how you
treated it back when you were merely weather* (well-fed → grateful, starved → resentful; the carvings
switch from weather to faces, ♥ devout / ◦ wary / ☠ hateful) — and **ascension**
([`SPEC_ENLIGHTENMENT`](docs/specs/SPEC_ENLIGHTENMENT.md)), a bounded ≈×5 lift of its brain *ceiling*.
Earned climb, not instant grant: evolution must still mutate its way up to the new roof. Your
reputation with your creations was accruing silently the entire time they didn't know you existed.

**3 · The company town — force leaks, wages scale.**
[`SPEC_BARGAIN`](docs/specs/SPEC_BARGAIN.md) is a labour-economics paper in costume. For every colony
pair the stronger asks one question — what is the most value I can extract from you? — and computes
three expected values: **annihilate**, **subjugate** (enslave at a zero wage), **wage/trade** (peace,
hire, license, trade). It takes the max. The spec is emphatic that the answer must be *emergent*: "that
efficiency gap lives in the cost constants, not in an `if prefer_wages` branch." And the economics are
real. Force keeps the whole product but only the fraction that survives defiance, minus enforcement and
war attrition; wages keep a slice — but keep it *reliably, at zero enforcement cost, in peacetime*. So
trade wins on arithmetic, never on an authorial thumb. Grudges narrow the bargaining range back toward
violence by collapsing the wage payoff. (Modules: `SPEC_LABOR` → `SPEC_SUBJUGATION` → `SPEC_WAGES` →
`SPEC_BARGAIN`.)

**4 · The chronicle — history is a product, and houses die badly.**
[`SPEC_MADNESS`](docs/specs/SPEC_MADNESS.md) and [`SPEC_DYNASTIES`](docs/specs/SPEC_DYNASTIES.md) treat
lineage as first-class output. Houses hold names, earned epithets, grudges. A house can end two ways:
honourably, eaten by a rival — or by **madness**, an accumulator fed by agitation and neglect. Go mad
and your earned epithet is overwritten with *"the Mad"*, your bloodline does **not** continue as a cadet
branch, and your name is kept forever as a gravestone. Survivors who watched it happen carry a permanent
dread of the keeper. Meanwhile [`SPEC_SENTIENCE`](docs/specs/SPEC_SENTIENCE.md) measures genetic
distance between houses; past a threshold they can no longer interbreed, and the log reads *"House X and
House Y have grown too strange to mingle."* The world writes its own Silmarillion as a side effect of
running.

**5 · Two clocks — Darwin outside, the schoolroom inside.** The learning is honestly two-layered and the
specs never blur them. Across generations a genetic algorithm mutates and mates genomes — even the
*wiring diagram* evolves ([`SPEC_NEAT`](docs/specs/SPEC_NEAT.md)). Within a single lifetime a
reinforcement learner adapts. The bridge between them is the payoff: an evolved `plasticity` gene sets
*how fast the individual learns*, so selection acts on learning ability itself — the Baldwin effect made
explicit. And in the Chill, colonies **dream**: replaying remembered experience at zero food cost, and
entering spring measurably smarter.

**6 · The snake eating its tail — the tank reads its own documentation.** An awakened colony can
*read*. [`SPEC_CODEX`](docs/specs/SPEC_CODEX.md) embeds a corpus of curated survival lore — Dwarf
Fortress digging, Minecraft shelter, Axelrod on cooperation — **plus this repository's own `SPEC_*.md`
files, loaded read-only**. The sandkings study the documentation of their own universe in order to play
it better, and because cooperation is the most-repeated lesson in that corpus, a colony that reads
widely drifts cooperative *on its own*. [`SPEC_TONGUE`](docs/specs/SPEC_TONGUE.md) closes the loop:
language is learned by masked-token prediction over the same shared space, so your words to a colony
literally reduce its uncertainty about the world.

### The seventh lens: the placebo arm

One engineering convention runs through all 77 specs. **Every subsystem sits behind a module-level gate
that defaults to inert**, and the acceptance test is that with the gate off the entire regression
battery is *byte-identical* to before the feature existed. `SPEC_BARGAIN` calls this its "TOP
INVARIANT" and verifies it with an RNG-counting spy — the feature may not so much as consume a random
number while disabled. It is the placebo arm of a drug trial applied to game features: before you may
claim your subsystem does anything, you must prove that at zero dose it does *nothing*.

That is why everything here is **baseline-ON** — a fresh run boots the full living system. The
subsystems are non-optional by design; there is no `--no-<feature>` opt-out for each one. The regression
battery isolates a controlled world by holding those module-level gates at their default (`run_tests.py`
sets them directly), not through the CLI. The only runtime feature toggles are `--no-neural` (rule-based
minds, for hosts without PyTorch) and `--no-web` (detach the web console); the political economy is
opt-**in** via `--subjugation` / `--bargain`.

---

## Quick start

**Install (out-of-box play — no Rust toolchain needed):**

```bash
pip install -r requirements.txt        # core: pure prebuilt wheels only (numpy, torch, pygame, …)
python sim/sandkings.py --live --fresh  # play the desktop terrarium
```

The core install is deliberately **Rust-free** — plain `pip install -r requirements.txt` never triggers a
`cargo`/`rustc`/`maturin` source build, so the game plays out of the box on any platform with wheels.

**Advanced surfaces (opt-in):** the web console (`--web` / `sim/dashboard.py`) and LLM-driven evolution
research pull Rust-backed deps (`pydantic-core`, `jiter` via `fastapi`/`openai`). Install them only if you
want them:

```bash
pip install -r requirements-advanced.txt   # adds fastapi/uvicorn (web console) + openai (LLM research)
```

Without the advanced deps, `--web` **fails soft**: the game prints a note and runs desktop-only. (In-game
saga narration via `--summarize-every` uses a local Ollama over plain HTTP and needs none of the above.)

```bash
python sim/sandkings.py --live --fresh

#  --live      real-time pygame window (omit for a headless GIF/soak run)
#  --sps N     live speed, steps/sec (default 5)
#  --fresh     ignore any saved tank and start a new world (overwrites terrarium.db)
#  --persist   the tank lives between sessions (sqlite autosave; always on — defaults to
#              terrarium.db whether resuming or fresh; --fresh overwrites it)
#  --save-every N   autosave interval in steps (default 600)
#  --steps N   run N steps then stop (headless) / auto-exit (live)
#  --harsh     harsher survival ramp
#  --canon     seed the canonical (Round B) houses
#  --num-colonies K, --width/--height/--depth   world shape (0 = random 3-5 colonies)
#  --tileset [NAME]   sprite-tile render (default STARTER); --cell PX  cell pixel size
#  --web / --no-web   the Keeper's Console web dashboard (ON by default)
#  --host H --port P  console bind address (default 127.0.0.1:8010)
#  --no-neural            rule-based minds (fallback for hosts without PyTorch)
#  --max-cores N          cap CPU footprint to N cores (default 2; 0 = all cores). Pins affinity +
#                         torch threads so the sim stays light and the machine responsive
#  --subjugation / --bargain   opt into the political economy (thralls / full bargain mode)
#  --brains / --workshops      opt into MAW noosphere Brain, Box-Cox labor optimizer, DF facets,
#                              phi-ratio colony sizing, and Zerg brood-organ workshops
#  --skirmish-tactics           opt into minimal RPG voxel-physics (stamina, 3D cover/elevation,
#                              wounded/downed/aid, parting strikes, max-2 composable feats)
#  --brains-llm                enable optional local Ollama adapter inside cognitive_ml.py
#  --profile NAME              preset runtime profile (classic | cognitive | experiment)
#  --seed N                    pin Python/NumPy/PyTorch RNG seeds
#  --no-render                 headless mode: skip per-step frame rendering and GIF encoding
#  --log [FILE]           write a per-turn JSONL chronicle (state + drama, every turn)
#  --log-every N          log every N steps (default 1)
#  --summarize-every M    every M lines, a local Ollama model writes a saga to <log>.story.md
#  --summary-model NAME   Ollama model (default qwen3:2b); fail-soft if Ollama is absent
#  --summary-host URL     Ollama host (default http://localhost:11434)
```

> Use whichever Python 3.10 interpreter has the deps installed (`torch`, `numpy`, `pygame`). On Windows
> that may be `py -3.10 sim/sandkings.py ...`. Avoid a bare `python` if it is not your 3.10 environment.

A fresh live run prints its active systems, e.g.:

```
[NEURAL]  hive minds active            [MAW-RL]  85:15 real-RL active
[REPR]    learned shared encoder basis [GUPPIES] the oasis pond lives
[CRICKETS] the dunes chirp             [SNARES]  webs and weirs catch the shoals
[CHAIN]   HYDRO — the oasis springs
```

**Feature toggles:** `--no-neural` (rule-based minds, for hosts without PyTorch) · `--no-web` (detach the
web console). **Economy & Noosphere/DF/Skirmish (opt-in):** `--subjugation` (capture broken enemies as thralls) · `--bargain` (the
full political economy — each pair chooses annihilate / subjugate / wage by net extraction; the wage market
lives inside this mode, supersedes `--subjugation`) · `--brains` (MAW-as-noosphere Brain, Box-Cox labor optimizer, `persona`-blended DF facets, $\phi$-ratio colony sizing) · `--workshops` (implies `--brains`, adds Zerg brood-organ workshops & woodcutting/tool bonuses) · `--skirmish-tactics` (minimal RPG voxel-physics substrate with masked Spawn steering) · `--brains-llm` (optional local Ollama adapter). **Everything else is baseline & non-optional** — the
brain, food web, hydro, siege, suzerainty, madness, revelation, fauna, dynamic population (colonies breathe
2–8 with succession) and the rest are always on; the regression battery disables them at the module-gate
level, not the CLI.

---

## The living systems

### 🧠 The brain — real deep-RL, *under* the GA
Neural colonies think with a **frozen shared encoder → evolvable readout** (the maw's 85% brain), plus
a small per-soldier layer. On top sits a **real reinforcement learner** (REINFORCE/policy-gradient),
layered *under* the neuroevolution (the GA still mutates/mates/grafts genomes across generations; the
RL learns within a lifetime — the two-timescale split honours DRQ's "value learning within a lifetime"):

- **85 % maw tier** — a gradient-trained policy emits a colony **directive** (aggression · mobility ·
  verticality · forage-mode). Learns by **RLOO** (leave-one-out baseline) + an **entropy** term
  (so colonies keep diverging), **warm-started from the genome's instincts** (never tabula rasa),
  its learning-rate set by the evolved `plasticity` gene and its discount by the `patience` gene, and
  it **dreams** through the Chill (elite self-distillation replay).
- **15 % spawn tier** — a shared, bounded per-soldier residual ("play").
- **NEAT-evolved topology** — the readout adapter's *connectivity* and hidden-node gains aren't fixed: a **NEAT** genome evolves
  the adapter's connection mask across generations while soldier folding and `MawPolicy` RL learn within a life —
  evolved readout structure, learned policy weights, on the frozen Kanerva substrate. (`sim/neat.py`, `SPEC_NEAT`.)
- **The breathing net** — capacity isn't a hard clamp: the per-layer neuron count and `read_reach` are
  **floating, semi-permeable, log-scaled, annealed** quantities that *breathe* — the net extends as it learns,
  reshaping only how the evolvable genes mutate (never the frozen substrate). (`SPEC_BREATH`.)
- **Learned encoder basis** — a k-means codebook fit to the real state manifold (≈28× better coverage
  than the old random one), shared/frozen so grafting stays intact. (Regenerate with
  `tools/fit_learned_basis.py`; the game falls back to a random basis if the file is absent.)

The maw narrates its learning in the drama feed ("*House X beats the war-drums*") and you watch
colonies grow distinct personalities.

### 🗣️ The Tongue — language, comprehension & the culture that drives survival
Colonies don't just act — they **learn to understand**, and understanding *catalyzes* the survival objective
(the north star: comprehension → farm, cooperate, economize → **technology**):

- **The Tongue** — each colony learns language *and* its world by **masked-token prediction** (predict the
  hidden word/state), over a shared ensemble embedding space. An evolved **`read_reach`** gene sets how far a
  mind reaches into the corpus. There's a **two-way keeper dialogue**: you can talk to an awakened colony.
  (`SPEC_TONGUE`, `SPEC_DIALOGUE`.)
- **First-order-logic meaning** — the Tongue stops learning an order-free *bag of words* and learns **who did
  what to whom**: communication as **subject–predicate–object triplets** (role-typed masked-slot prediction),
  entity-canonicalized through a precomputed WordNet index. Relational intent, not part-of-speech syntax.
  (`SPEC_FOL_TONGUE`.)
- **Comprehension drives the RL** — a colony that comprehends more transcribes knowledge to a shared **logos**
  and (across non-hostile edges only) *shares* it — that diffusion **is** technology. Diplomacy-gated (enemies =
  broken comms) and Maslow-gated (famine collapses culture back to survival). (`SPEC_COMPREHENSION_RL`.)
- **Ensemble embeddings** — the word-space is a **learned mixture of 6 embedding models** (BERT / GloVe /
  word2vec / Jina / Nomic / MiniLM) aligned by relative-representations, the blend learned by the masked-
  prediction loss itself. (`SPEC_ENSEMBLE_EMBED`.) The represented vocabulary itself **grows** — each anchor
  radiates a concept cloud of learned neighbours. (`SPEC_VOCAB_EXTEND`.)
- **The Codex** — a read-only slice of source/lore (how the world works — that it rewards cooperation, echoes of
  Minecraft & Dwarf Fortress) that a colony can **read as a lesson**, nudging its dispositions toward better
  environment-extraction. (`SPEC_CODEX`.)
- **The J-lens** — read (and gently *steer*) a colony's unspoken thoughts — the interpretability probe made
  actuator. (`SPEC_JLENS`.)

### 🐟 The food web — a weather-rotated RPS ecosystem
Three harvestable **guilds** whose abundance rotates with the seasons, so no single food is ever best
and colonies must **adapt their foraging** (which the maw *learns* via its forage-mode directive):

| guild | booms in | becomes food via |
|---|---|---|
| **Guppies** (+ algae) | Flood / Growth (wet) | catch → oasis FOOD |
| **Crickets** (land swarm) | Dust (dry) | land FOOD + fall into water |
| **Fauna bounty** | Dust / Chill (dark) | CORPSE on the kill |

Coupled into one web: crickets eat crops (a pest) → fall into the water (a guppy feast, flood-amplified)
→ fauna cull the swarm; guppies' diet spans algae + crickets + crop droppings. **Snares** — spider webs
and keeper string/toothpick weirs by the water — passively catch guppies and crickets. See
[SPEC_FOOD_WEB.md](docs/specs/SPEC_FOOD_WEB.md) and [SPEC_GUPPIES.md](docs/specs/SPEC_GUPPIES.md).

### 🌦️ World & weather
A closed **biome**: a water-level and sunlight budget you set behind the glass, from which weather
*emerges*. Four seasons (**Flood · Growth · Dust · Chill**, 400 steps each) scale the keeper's dole and
gate crop growth; storms, hail, floods (Nile-style silt), cold snaps and heat waves come and go. A
per-cell **HYDRO** flow-sim springs the oasis, floods and pools; colonies dig rivers, reservoirs and
dikes and raft across the water. (`SPEC_SEASONS_AND_STONE`, `SPEC_BIOME`, `SPEC_WEATHER`, `SPEC_HYDRO`.)
One weather event infests the *living*, not the land: a **mite storm** puts mites under the skin — an infested
unit becomes a contagious host, and the colony must quarantine, cleanse, or **cull** the afflicted before the
plague spreads. (`SPEC_MITE_STORM`.)

### ⚔️ War, survival & the fall of empires
A full survival→war→conquest→revolt loop (mapped to the Aztecs-meets-Cortés and Sparta/Rome lineage in
[INSPIRATIONS.md](INSPIRATIONS.md)):

- **Fish, forage, hoard or starve** — reliable early food (fishing, perennial berry shrubs), then winter
  bites: an unprepared colony truly starves in the Chill while a stockpiled one rides its hoard, and the
  maw *learns* to store ahead of the cold. (`SPEC_FLORA`, `SPEC_WINTER`.)
- **Dog-eat-dog scarcity war** — the starving raid to *eat*; plunder moves food; the fallen are
  cannibalised. (`SPEC_SCARCITY_WAR`.)
- **A conqueror imposes a new order** — a dominant power imposes tributary vassalage and a **Pax** stills
  its vassals' wars, until a two-sided **repression ↔ resistance** loop (the vassal withholds and
  sabotages tribute, the overlord pays the iron fist, and a *krypteia* memory shortens each next fuse)
  breaks the order in **revolt** and war resumes. Whether the order endures depends on the overlord's
  temperament — the **whip** (aggressive, Mycenae/Sparta) falls to revolt; the **wage** (peaceable,
  Minoan) endures but foot-drags. (`SPEC_SUZERAIN`, `SPEC_REPRESSION`, `SPEC_DIFFUSE_RESISTANCE`.)
- **The siege train — you *see* it fly** — a besieging house lobs catapult shot (area splash + fire),
  looses fast **ballista** bolts (`»`, direct anti-armor hits), and rolls a mobile **siege tower** (`⊓`)
  that crosses open ground to breach the enemy's palisade. (`SPEC_SIEGE`, `SPEC_TECH`.)
- **Chemical & Cortés-style deception** — a siege house lobs a **poison bomb** that blooms a decaying
  cloud (`§`); and because foragers now follow real **ant-colony pheromone trails** (stigmergy — the
  scent the sim always deposited but never read), an enemy can plant a **covert false trail** that lures
  your own foragers into the poison. (`SPEC_CHEMICAL_WAR`.)
- **Kin-recognition combat — the antenna** — soldiers no longer *omnisciently* detect foes. Each carries a
  learned **antenna** that reads a rival's pheromone **frequency band** to tell blood from stranger — a
  Boltzmann strike policy over a heritable **genetic instinct** (hold own band, strike out-of-band),
  refined by selection. It has **room for error**: a mis-tuned antenna mis-reads a near band and **friendly-
  fires** on a sibling or ally — and the maw, Spartan/Aztec, **culls its own** defective member, pruning the
  bad lineage before a mis-strike on an ally can ignite a ruinous war. Every constant is *derived*, never
  authored (the settle threshold is the friend/foe class count itself). (`SPEC_SKIRMISH_COMBAT`.)

### 💀 Madness & extinction
A house left highly agitated **and** keeper-hated slowly ravens toward **madness** — and, unrelieved, dies
raving, its bloodline going *extinct* (the slot refills with a fresh, unrelated house) and its name kept
forever as a disgraced gravestone, "the Mad." Survivors turn wary of the keeper who rotted it. It is rare
by design — a slow accumulator, not a coin flip. (`SPEC_MADNESS`.)

**Metamorphosis** runs the other way: as a maw grows it turns more intelligent and psionic, and its armored
insectoid mobiles — useful only while it is small — eventually **"pop open" to birth a new breed** (bipedal,
four-armed), cruelty accelerating the change, up toward the final **Shade** stage. Size × cruelty, three physical
stages. (`SPEC_METAMORPHOSIS`.)

### 🔮 Revelation & the priesthood
The keeper is a god the maws half-perceive through the glass, and the night sky is its scripture. A **sign**
burns beyond the glass (`∞` `Ω` `✶` `†`), and colonies must **learn to decode it** — a per-house *literacy*
that rises with exposure (Plato's cave: the sign just *is*; the work is reading it). Each decode pays a
different, always-useful boon by sign kind: unearthed **writing** teaches a technology, **omens** stir the
blood or promise plenty, a divine **edict** raises the house, an **anchor** sign teaches an awakening
*concept* the maw then perceives and speaks (reshaping its word-space toward enlightenment), and an
**ouroboros** sign is composed from the world's own state — the maw reads about its own kings and its own
mad houses, the wheel that eats its tail.

A small **priest caste** (below the managers) channels the signs: **mad prophets** (`violet`) decode fast
but pay in madness — those who cannot bear the "great mind" *break* (Cthulhu) — while ordained **soothsayers**
(`gold Ω`) decode steadily and levy a political **tithe**. Priests offer captured tribute to the gods in
**Aztec sacrifice** (easing madness, appeasing the keeper), and a zealous priesthood drives **holy war** on
the infidel houses that read the glass differently. (`SPEC_REVELATION`, `SPEC_MADNESS`.)

Above them, the **chief-priest managers** are the maw's **Aztec warrior-priests**: they *literally do what
they must*, channelling the maw's will down the **`MAW → MANAGER → SWARM`** pipeline as **pheromone commands**
the swarm obeys. The maw is their **divine mediator — the hive mind itself**: a stationary queen the soldiers
half-worship, whose collective will the managers translate into scent for the faithful to act on. (Open the
`M` screen to watch the command pipeline and pheromone bars.)

### 🕷️ Fauna, politics, economy, tech
- **Fauna & domestication** — DF-invader incursions (spiders, scorpions, snakes, anteaters, birds, beetles,
  predatory guppies…), one wild pack at a time, doubled in the dark seasons, killed for a corpse-feast
  bounty — or **tamed**. A unit beside a wild beast rolls a **danger-scaled** taming (an ant or bee is
  easy, a cat near-impossible — you don't tame a lion), then feeds it or it reverts: tamed ants forage and
  dig, bees make **honey** and pollinate, predators give air/ground support. (`SPEC_FAUNA_ECOLOGY`,
  `SPEC_DOMESTICATION`.)
- **Politics & economy** — trust, truces, gift envoys, coalitions against a hegemon, betrayal; and a
  three-tier labor-value spectrum (subjugation ↔ wages ↔ bargain) unifying war and peace on one economic
  continuum. (`SPEC_POLITICS`, `SPEC_BARGAIN`, `SPEC_WAGES`.)
- **Evolution** — the GA now selects for **fitness** (a fitness-weighted tournament seeds each new
  arrival — survival of the fittest), not a coin flip. (`SPEC_SELECTION`.) And genomes carry heritable
  **affordances** — a behavioral repertoire (scorched-earth, granaries, livestock) that each act as a
  genome **liability/asset** selection can prune or spread. (`SPEC_AFFORDANCES`.)
- **Tech & machines** — native tech (fire, farming, metallurgy) the maws earn, foreign tech the keeper
  gifts (abacus → … → a raspberry pi), a buried wreck with a QBasic-flavored register VM, spears,
  palisades, rams, fire that spreads. (`SPEC_TECH`, `SPEC_MACHINE_AGE`.)
- **Dynasties & the saga** — every maw belongs to a named house that remembers; respawns are cadet
  branches, epithets are earned, betrayals become blood feuds, and the chronicle writes it all down
  (`H` key; `SPEC_DYNASTIES`).

---

## Live controls

`SPACE` pause · `S` single-step (paused) · `+/-` speed · `TAB` view (top-down / slice / iso) ·
`< >` (or `UP/DOWN`) z-level · `R` glyph/block · `P` pheromone overlay · `G` GIF capture ·
`M` manager screen · `B` **live broadcast** (AI caster; `UP/DN` scroll when open) · `H` saga · `I` look-cursor
(then arrows to move; **Shift+arrow jumps 10, hold to pan**) · `L` **legend (full key list)** · `ESC` quit.

**Keeper's hand:** `1` drop food · `w`/`d` irrigate / deluge · `j` sow seeds · `x`/`c` water level ·
`a`/`z` sunlight · `5` gift tech · `2-4`/`6-8`/`0` release fauna · `u` firecracker · `9` drought ·
`[`/`]` cold / heat wave. Press `L` in-game for the authoritative list.

The HUD shows the season, the `Pond:` and `Swarm:` abundance lines rising and falling with the weather,
and a color-coded live drama feed.

**The legend (`L`)** is a **collapsible accordion** — categories (beasts, hazards, siege, sky, spawn, terrain,
reading, …) you fold and unfold with a click, so the key stays readable as the world grows:

![The collapsible legend accordion](docs/img/legend.png)

**The mind screen (`M`)** opens a maw's head: its live **thoughts** as decoded concept-probes
(`jealousy`, `self`, `beyond`, …), the **MAW → MANAGER → SWARM** command pipeline and pheromone bars, its
relations and decisions, and each top soldier's own thought — the neural hive made legible:

![The mind screen — a maw's thoughts and command pipeline](docs/img/mind.png)

**The live broadcast (`B`)** turns the tank into theatre. An always-on **AI caster** — a local Ollama model
(`qwen3.5-oc:4b`) on its own thread, so the sim never pauses for it — watches a rolling window of the world and
narrates it in real time as successive **AGES** (spans of steps): the houses' fortunes, wars and betrayals, madness
and enlightenment, granaries and irrigation, water and weather, the signs beyond the glass — sportscaster-cadence,
but for a war of survival. It accrues continuously and scrolls (`UP/DN`) so you can read back the whole saga of a run.
This is distinct from the `--summarize-every` **chronicle** (a file-based saga written to `<log>.story.md`); the
broadcast is the *live* feed.

![The live broadcast — the AI caster narrates the age](docs/img/broadcast.png)

*Deep in a run (Year 4): the caster reads madness twisting faith in Dreis-Mern's ranks, House Six-Vik's paper
alliances, a maw collapsing "under the weight of its own granaries," and enlightenment making one house "a singular
storm" — every salient thread of the turn, framed as an age.*

---

## The genome (evolvable genes)

`aggression`, `tunnel_preference`, `expansion_rate`, `defense_investment`, `fertility`, `resilience`,
**`patience`** (the RL discount / temperament), **`plasticity`** (the RL learning-rate; the Baldwin
effect), `loyalty`, plus `foraging_range`, `swarm_threshold`, and brain-size genes. The GA
mutates/mates/grafts these across generations; the RL warm-starts from and is tuned by them within a life.

---

## Project map

- `sim/sandkings.py` — the simulation (world, colonies, food web, seasons, fauna, politics, keeper, entrypoint).
- `sim/maw_brain.py` — the real-RL maw/spawn policies (RLOO, entropy, warm-start, dreaming, directives).
- `sim/neural_hive.py` — the frozen encoder (ZCA + Kanerva codebook) + evolvable readout + soldier layers.
- `sim/neuroevolution.py` — the GA (mutate/crossover/graft). `sim/neat.py` — NEAT topology evolution of the readout adapter.
- `sim/live_view.py` — the pygame viewer + HUD.
- `tools/` — `fit_learned_basis.py` (fits `learned_basis.npz`), `measure_objective.py` (RL metrics), `experiment_procedure.py` (seeded experiment runner & capability reports).
- `run_tests.py` — the single-process regression battery (`tests/test_*.py`).
- **Design docs** — `docs/specs/SPEC_*.md` (per-subsystem specs, indexed in [SPEC_INDEX.md](docs/specs/SPEC_INDEX.md)),
  `docs/decisions/` (accepted designs), [INSPIRATIONS.md](INSPIRATIONS.md).

---

## Heritage & license

Bootstrapped from **[DRQ — Digital Red Queen](https://sakana.ai/drq)** (Sakana AI & MIT): DRQ's Core War
self-play seeded the RL environment before Sand Kings diverged into its own game. DRQ's original README
and paper attribution are preserved verbatim in [docs/DRQ_UPSTREAM.md](docs/DRQ_UPSTREAM.md); the Core War
engine under `src/corewar/` is from [rodrigosetti/corewar](https://github.com/rodrigosetti/corewar).
Licensed **MIT** — see [LICENSE](LICENSE).
