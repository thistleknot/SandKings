<!-- Spec: no governing spec found. Basis: operator instruction 2026-12-06 (extract DF 53.10 mechanics for DRQ MAW/Spawn simulation). Task: none (research doc, no code). -->
# Dwarf Fortress 53.10 mechanics extraction (for DRQ MAW/Spawn)

## Provenance and limits (read first)

- **NOT DECOMPILED.** `mcp__rea__*` could not analyze any binary: `rea` returned `provider_unavailable` (Ghidra: `GHIDRA_INSTALL_DIR` unset and Java is JRE 11.0.8, needs full JDK 21+; Hopper: unsupported on win32; IDA: `REA_IDA_MCP_CONFIG` unset). So there are **no verified function addresses, pseudocode, formulas, or numeric thresholds from code**. `xrefs`, `analyze_function`, and `procedure_pseudo_code` were never run. `dfhooks_dfhack.dll` was not analyzed (only grepped).
- **What was done instead:** all printable ASCII runs (>=6 chars) of `Dwarf Fortress.exe` were extracted, 67,682 strings. Offsets below are **file offsets (hex)** of the string literal, not virtual addresses and not code. Source list: `.tmp/df_strings.txt`.
- **Version finding.** The folder is named `df_53_10_win`, but the exe PE TimeDateStamp is `0x6963A10B`. `hack/symbols.xml` has exactly that stamp under `v0.53.11 win64 ITCH`. `symbols.xml` has no 53.10 table. [observed] The binary is the 53.11 ITCH build. The 53.11-vs-53.10 offset check could not be done because there is no 53.10 reference.
- **symbols.xml content.** It holds only `global-address` and `vtable-address` entries. It has no enum or struct layouts (no `job_skill`, `unit_thought_type`, etc.), so it cannot supply field layouts or enum values.
- **Fixed values vs open.** Anything under "Constants" is read from a raw file. Anything under "OPEN" is not in these artifacts and needs a decompiler or the df-structures repo.

Reproduce a string hit: `grep -a "<offset>|" .tmp/df_strings.txt`.

## Water Works

**Observed (string hits, exe file offsets)**

| Item | Evidence |
|---|---|
| Screw pump: moves liquid up from the level below to the pump's own level | `15F2B00` "Use a screw pump to move liquids upward from the elevation below the pump to the same elevation as the pump." |
| Pump directions and manual control | `15BDA20..15BDA68` "Pumps from the west/south/east/north"; `15BDA80` "Start Pump Manually"; `15BDA98` "Stop Pumping Manually" |
| Pump power | `15F25D0` windmill powers millstone/screw pump (wind not strong everywhere); `15F2B70` water wheel must sit over **flowing** water |
| Floodgate: needs lever or pressure plate; controls fluid flow between spaces | `15F2C90` |
| Bars/grates block creatures, pass fluids and items; buildable over open space, stairs, ramps, liquids | `15F2F60`, `15F3670` |
| Pressure plate trigger can be water/magma depth | `15F3D30` (text truncated in extraction) |
| Multizone overflow zone UI | `15E5CA0` "Multizone Flood Overflow" |
| Labors | `1657200` PUMP_OPERATOR, `16579B8` OPERATE_PUMP, `1657A18` HAUL_WATER, `165FDB0` "Pump Operation" |
| Flow display toggle | `15D4A28` `[SHOW_FLOW_AMOUNTS:`; raw: `d_init_default.txt:92 [SHOW_FLOW_AMOUNTS:NO]` |
| Material flag | `16628F0` EVAPORATES (a material token; whether it governs open water is not established) |
| Global flow list | `symbols.xml` `flows` = `0x14265c420` (STEAM), `0x14264f9c0` (ITCH), `0x1426552e0` (CLASSIC); `flow_guide_next_id` ITCH `0x142308f90` (`symbols.xml:1303`) |
| Vtables | ITCH: `building_floodgatest` `0x141616db8`, `building_screw_pumpst` `0x14160f520`, `building_water_wheelst` `0x141610c60`, `block_square_event_frozen_liquidst` `0x14160d858` |
| Onboarding text | `15C9DF0` "re-designate the damp stone... 3x3 room around the stairs"; `15C9E60` "build Walls around the stairs until the leaking water is blocked off" |

**OPEN (not in these artifacts).** The 1-7 depth model, how pressure propagates (the bound of 7 is standard DF knowledge, [empirical:uncited] here and not seen in the binary), evaporation rules and rates, flow update order, and the damp/warm tile test (see section 2). Needs decompilation of the liquid update path, starting from the `flows` global and `building_floodgatest` / `building_screw_pumpst` vtable methods.

**DRQ design note.** Model water as an integer 0-7 per tile. Pumps are one-level-up transfers gated by power. Floodgates are boolean passability for liquid. These are design choices and are not verified against the binary.

## Terrain Modification

**Observed**

| Item | Evidence |
|---|---|
| Dig cancel on warm stone | exe `160C6C0` "Digging designation cancelled: warm stone located."; short form `1658EA0` "Dig canceled (warm)"; announcement key `165D8F8` DIG_CANCEL_WARM |
| Dig cancel on damp stone | exe `160C6F8` "Digging designation cancelled: damp stone located."; key `165D908` DIG_CANCEL_DAMP |
| Pre-warning keys | `1727170` DAMP_STONE_WARNING, `1727188` WARM_STONE_WARNING |
| Raw announcement config | `announcements.txt:64 [DIG_CANCEL_WARM:A_D:D_D]`, `:65 [DIG_CANCEL_DAMP:A_D:D_D]` (both a display flag set; no thresholds) |
| Designation set | `15EA260/15EA280` Channel mining; `15EA370/15EA388` Ramp mining; `15EA398/15EA3B0` Stair mining; `15EA320` "Removing stairs/ramp/constructions"; `15C2478/15C2488` Start/End stairway |
| Channel | `15EB718` "Dig a channel, making a ramp on the level below." `15CB790` mines out floor or wall at the current level and digs a ramp below; `15CC360` "If there's no solid ground below... channeling will destroy the floor" |
| Ramp | `15EB808` dig a ramp, going up. `15CB5F0`/`15CB660` needs space above and an adjacent wall with open floor above. `15CB6B0` ramp into a same-level wall connects to the level above and removes the ceiling |
| Stair | `15EB770` must span multiple elevations. `15F2A70` built stairs must span at least two elevations |
| Constructed ramp | `15F29D0` build next to a wall, space above must be empty, needs boulder/block/wood |
| Remove construction | `15EB650` also designates all stairwells and ramps |
| Tile memory strings | `15F4D98` "Updown stair (remembered)", `15F4DB8` "Upward ramp (remembered)" |

**OPEN.** The tile test that fires the cancel (whether it reads a temperature value, a liquid-adjacent flag, or an aquifer flag) and the evaluation timing (at designation, at job start, or at dig completion). The strings only prove both gates exist and are announcement-driven. Warm is standard-DF magma/heat, damp is aquifer/liquid-adjacent, but that is [empirical:uncited] and not established from the binary.

## Skills

**Observed**

- Rank ladder, contiguous at `165F318..165F3C0`: Dabbling, Novice, Adequate, Competent, Skilled, Proficient, Talented, Professional, Accomplished, High Master, Grand Master, Legendary (gaps between `165F368` and `165F380`, and between Accomplished and High Master, are unread; further names may sit there, e.g. an "Expert" string exists separately at `15E61B8` and "Master" at `15BC70C`). Exact hits: `165F318` Dabbling, `165F324` Novice, `165F330` Adequate, `165F340` Competent, `165F350` Skilled, `165F358` Proficient, `165F368` Talented, `165F380` Professional, `165F390` Accomplished, `165F3A0` High Master, `165F3B0` Grand Master, `165F3C0` Legendary. Level numbers per name were not verified from the binary (the standard Dabbling=0 .. Legendary=15 mapping is [empirical:uncited]).
- Labor/skill token block `1657808..1657B00` (contiguous, in this order): SWORDSMAN, MACEMAN, PIKEMAN, BOWMAN, BLOWGUNMAN (each with MASTER_ form), MINING `165789C`, WOODCUTTING, CARPENTRY, ENGRAVE_STONE, MASONRY, PROCESSFISH, TRAPPING, WEAVING, BREWING, CLOTHESMAKING, MILLING, PROCESSPLANTS, CHEESEMAKING, HERBALISM, CUTGEM, ENCRUSTGEM, SIEGEOPERATE, POTASH_MAKING, LYE_MAKING, GLAZING, BURN_WOOD, OPERATE_PUMP, PRESSING, BEEKEEPING, HANDLE_VEHICLES, HAUL_TRADE, PULL_LEVER, HAUL_WATER, BUILD_ROAD, BUILD_CONSTRUCTION, FORGE_WEAPON/ARMOR/FURNITURE, METAL_CRAFT, CUT_GEM, ENCRUST_GEM, WOOD_CRAFT, PAPERMAKING. These are labor tokens, which overlap but do not equal the skill enum.
- Crafting-focused values in raw: `entity_default.txt:412 [VALUE:CRAFTSMANSHIP:50]`, `:414 [VALUE:SKILL:30]`, `:411 [VALUE:MERRIMENT:15]`.
- Strings `15BCCE0..15BCD10` "Skilled hunter / Talented hunter / Great hunter / Legendary hunter" show the rank names reused in reputation text.

**OPEN.** XP-per-level thresholds, rust, speed and quality multipliers, and skill category grouping. None of these appear as strings, so they are in code data that was not decompiled.

## Preferences

**Observed**

| Item | Evidence |
|---|---|
| Preference phrasing | `15FADD0` " likes ", `15FADB8` " prefers to consume ", `15FAD00` " absolutely detests " |
| Outdoor preference | `15FAF20` "likes working outdoors and grumbles only mildly at inclement weather." |
| Work preference | `168FCA8` "prefers working alone" |
| Site preference | `167A678` LIKES_SITE, `167BF90` likes_site |
| Favorite-animal triggers | `1690410` "acquired favorite animal as pet", `1690450` "near favorite animal", `16907B8` "ate favorite animal while starving", `1690EB8` "view favorite animal caged"; `1628688` "I had to eat one of my favorite animals to survive." |
| Arts favorites | `162A290` favorite music, `162ADB0` favorite poetry, `162A2E8` favorite dance; `1630338` "favorite" |
| Opinion strings | `1625EA8` "I am not fond of this.", `1624F80` "This is distressing.", `1625C40` "This isn't distressing." |

**OPEN.** Preference categories (material/item/creature/color/plant/shape), how many each dwarf rolls, and exact trigger thresholds. Not recoverable from strings.

## Thoughts

**Observed**

- Mood and stress states, exe strings: `15BA6E0` "Throwing a tantrum!", `15BA8B8` "Possessed by unknown forces!", `15BA8D8` "Peculiarly secretive...", `15BA8F0` "Has the aspect of one fey!", `15BA9A8` "Distressed!", `15BB060` "Easily stressed", `15BBBA0` "Stressed", `15F4B28` "You are in a fell mood.", `15F4B40` "You are in a macabre mood.", `15F4A00` secretive, `15F49E8` fey, `15F49B8` possessed, `15F4A98` tantrum, `15F4C58` "You are stressed. View your status for more information."
- Strange mood: `1658BF8` "Strange mood", `1658C78` "(Strange mood) Building claimed", `15BA7D8` "Corrupt Strange Mood: ", `15B3E28` "Strange moods", `15C1C48` "Strange Moods". Raw: `announcements.txt:101 [STRANGE_MOOD:A_D:D_D]`, `:107 [MOOD_BUILDING_CLAIMED:A_D:D_D]`.
- Stress outcomes (announcement keys and labels): `16598D0` "Citizen overwhelmed by stress", `16598F0` "Citizen lost to stress", `1659908` "Tantrum", `1659BA0` "Tantrum (possessed by ghost)"; keys `165DDD0` STRESSED_CITIZEN. Raw: `announcements.txt:192 STRESSED_CITIZEN`, `:193 CITIZEN_LOST_TO_STRESS`, `:194 CITIZEN_TANTRUM`, `:295 POSSESSED_TANTRUM`.
- Pressure thought text: `1622250` "I'm at my best under pressure.", `16222E8` "I don't handle pressure well.", `1622770` "I've been under some pressure.", key `1641068` UNDER_PRESSURE.
- Stress help text: `161A0B8` "Affects ability to withstand pain and stress.", `161A4F8` "--> Vulnerable to stress", `15FBC80` "more prone to stress".
- Mood-trigger status text in a `15F49xx..15F4Cxx` block (see above) is player-facing only.

**OPEN.** The thought-type enum, per-thought stress values and decay, the stress accumulation thresholds that trigger tantrum or "lost to stress", and the strange-mood eligibility gate (skill level, population, rolls). None are in the strings.

## Dispositions

**Observed**

- Personality facets, contiguous exe token block `16610B8..1661810` (order of appearance in the exe; includes some non-personality tokens between hits that were omitted): FRIENDLINESS, POLITENESS, DISDAIN_ADVICE, BRAVERY, CONFIDENCE, VANITY, AMBITION, GRATITUDE, IMMODESTY, VENGEFUL `1661140`, CRUELTY, SINGLEMINDED, HOPEFUL, CURIOUS, LEISURE_TIME, COMMERCE, ROMANCE, LOVE_PROPENSITY `16611A8`, HATE_PROPENSITY, ENVY_PROPENSITY, CHEER_PROPENSITY, DEPRESSION_PROPENSITY, ANGER_PROPENSITY, ANXIETY_PROPENSITY, LUST_PROPENSITY, STRESS_VULNERABILITY `1661248`, IMMODERATION, WASTEFULNESS, DISCORD, then BASHFUL `1661710`, PRIVACY, PERFECTIONIST, CLOSEMINDED, TOLERANT, EMOTIONALLY_OBSESSIVE, SWAYED_BY_EMOTIONS, ALTRUISM, DUTIFULNESS, THOUGHTLESSNESS, ORDERLINESS, GREGARIOUSNESS, ASSERTIVENESS, ACTIVITY_LEVEL `16617E8`, EXCITEMENT_SEEKING `16617F8`, plus ABSTRACT_INCLINED `16615F8`, ART_INCLINED `1661610`, IMAGINATION `16615E8`.
- Values, contiguous `1661290..1661358` and `16613B0..16613E0`: ARTWORK, COOPERATION, INDEPENDENCE, KNOWLEDGE, INTROSPECTION, SELF_CONTROL, TRANQUILITY, HARMONY, MERRIMENT, CRAFTSMANSHIP, MARTIAL_PROWESS, HARD_WORK `1661338`, COMPETITION, PERSEVERANCE; FRIENDSHIP, CUNNING, ELOQUENCE, DECORUM, TRADITION. LAW, LOYALTY, FAMILY, POWER, TRUTH, FAIRNESS, SKILL appear in the raw entity file.
- **Culture value defaults (raw), `entity_default.txt:391-414`:** LAW 30, LOYALTY 30, FAMILY 30, FRIENDSHIP 30, POWER 0, TRUTH 30, CUNNING 0, ELOQUENCE 0, FAIRNESS 15, DECORUM 0, TRADITION 0, ARTWORK 30, COOPERATION 15, INDEPENDENCE 5, STOICISM 5, KNOWLEDGE 15, INTROSPECTION 0, SELF_CONTROL 0, TRANQUILITY 0, HARMONY 0, MERRIMENT 15, CRAFTSMANSHIP 50, MARTIAL_PROWESS 15, SKILL 30. (These are the entity default; the range semantics are not stated in the file.)
- Work-ethic hook: `1661338` HARD_WORK value token. Mood-susceptibility facets: ANGER_PROPENSITY, ANXIETY_PROPENSITY, DEPRESSION_PROPENSITY, STRESS_VULNERABILITY.

**OPEN.** Facet numeric range (standard DF is 0-100 with 50 neutral, [empirical:uncited]), the facet-to-stress weights, and the work-ethic and stress thresholds. Not in strings.

## Next work item (highest-ranked untested)

- **Ghidra 12.1.4 Extraction Complete (2026-12-08):** Configured `GHIDRA_INSTALL_DIR=C:\tools\rea-deps\ghidra\ghidra_12.1.4_PUBLIC` and `JAVA_HOME=C:\tools\rea-deps\jdk\jdk-21.0.12.1+1`, imported `Dwarf Fortress.exe` into `H:\Games\Dwarf Fortress\df_53_10_win\rea_extracted\ghidra_proj\df_proj`, and decompiled **29 functions** across all 6 categories (`water_works.c`: 6, `terrain_modification.c`: 2, `skills.c`: 8, `preferences.c`: 4, `thoughts.c`: 7, `dispositions.c`: 2).
- **Extracted Summary:** `H:\Games\Dwarf Fortress\df_53_10_win\rea_extracted\features.md` and `manifest.json`.
