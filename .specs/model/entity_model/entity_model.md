# Entity model

Brownfield recovery, 2026-12-21. This is a conceptual model of in-memory objects, not a database schema. PK and FK describe logical identity and references unless explicitly implemented; they do not claim database enforcement. Float means Python float unless an array dtype is stated; bounds listed as intent must be verified at each entry point. See [requirements](../../reqs/requirements.md) and [file ontology](../file_ontology.md).

| Entity and source | Attributes, types and identity | Validation and relationships |
|---|---|---|
| World / Terrarium (`VoxelWorld`, `SandKingsSimulation`, `sim/sandkings.py`) | Logical PK: run identity (not a persisted field); spatial voxel arrays, simulation step integer. | Spatial positions are integer 3-tuples in world bounds; contains colonies and pheromone layers. Exact array dtypes and bounds depend on construction. |
| Colony (`Colony`) | `colony_id: int` logical PK within a run; `house: str`, `generation: int`, `founded_step: int`, `currency: float`, `keeper_sentiment: float`, `breached: bool`, `stage: int`. | `colony_id` identifies the slot; house identity can change on respawn. Sentiment is documented 0..1; stage begins at 1. Owns a maw, units and genome. |
| Maw (`Maw`) | `colony_id: int` logical PK and FK to Colony; `position: tuple[int,int,int]`, `health: int`, `food_stored: int`, `alive: bool`, `genome: ColonyGenome`. | `take_damage` clamps health to zero; spawning requires food, costing 3 for worker/scout and 6 for soldier. Shares colony genome. |
| Unit / Spawn (`SandKing`) | `unit_id: int` logical PK; `colony_id: int` FK; `position: tuple[int,int,int]`, `unit_type: UnitType`, `health: int` initially but damage can produce float, `carrying: str or None`, `laboring_for: int`, `wage_ratio: float`. | Position must be in bounds for world operations; `laboring_for=-1` means free, otherwise references the extractor colony. Wage ratio describes birth-colony share. |
| Genome (`ColonyGenome`, `NeatGenome`) | Logical PK: owning lineage/version, not a stored database key; aggression, fertility, resilience and other traits are float; brain_hidden, brain_depth, read_reach are int; topology contains node and connection genes. | Mutation clips named normalized traits to [0,1]; foraging range >=5 and swarm threshold >=10 on mutation. NEAT connection innovation identifies structural history; no self-loop for registry innovation. |
| PheromoneGrid (`PheromoneLayer`) | Logical PK: owning run/layer and spatial coordinates; array values are numeric, dtype and dimensions defined by constructor. | Represents spatial signals; valid indices must fit the array; exact decay and bounds are source-defined, not asserted here. |
| RelationPair (`politics.Relation`, `Diplomacy`) | Composite logical PK/FKs `(a: int, b: int)` to directional colony slots; `trust: float`, event steps: int. Truce uses unordered pair and expiry step. | `adjust` clamps trust to [-100,100]; directional relations differ from unordered truce and alliance keys. |
| Dynasty / ChronicleEntry (`chronicle.py`, `Colony`) | Dynasty logical identity: house name and lineage context; `generation: int`, `founded_step: int`; entry tuple `(step: int, text: str, salience: int)`. | No independently declared dynasty or entry class or enforced PK; entry order/tuple position is contextual. History follows houses and can be pruned. |
| Claim and evidence (planned; REQ-031) | Claim key `(planting season, oasis)`; holder identity `(slot, founded_step)`; evidence carries unique trial identity, planting step, seed cost and outcome. | Maximum 16 claims per holder and 32 evidence records per claim, oldest first eviction. Relays preserve trial identity and copies survive another holder's death. |
| Choice record and outcome (planned; REQ-032–033) | Unique dispatch identity; both house and founding identities, step, food, loyalty, trust, action, escrow debit, outcome and directional trust delta. | Terminal outcome is set once; pending is explicit. Maximum 800 records, oldest first eviction. Stored observations are separate from inferred motives. |
| KeeperAction | Conceptual event; logical identity is run and event occurrence, no asserted stored PK. Kind and target depend on action; action may affect world or colony. | Hands and gifts are supported intent; validate target and feature availability at the implementation entry point. |
| Directive / Policy (`maw_brain.MawPolicy`, `ColonyMawRL`, `ColonySpawnRL`) | Policy logical identity is owner and policy version; neural parameters are tensors; directives are produced values, not an asserted persistent entity. | Finite directives are required by NFR-001. Intended 85:15 learning allocation is a requirement, not an observed guarantee. |

```mermaid
erDiagram
    WORLD ||--o{ COLONY : contains
    WORLD ||--o{ PHEROMONE_GRID : contains
    WORLD ||--o{ KEEPER_ACTION : receives
    COLONY ||--|| MAW : has
    COLONY ||--o{ UNIT : contains
    COLONY ||--|| GENOME : uses
    COLONY ||--o{ RELATION_PAIR : source
    COLONY ||--o{ RELATION_PAIR : target
    COLONY }o--o| DYNASTY : belongs_to
    DYNASTY ||--o{ CHRONICLE_ENTRY : records
    COLONY ||--o{ CLAIM : holds
    CLAIM ||--o{ EVIDENCE : supported_by
    DYNASTY ||--o{ CHOICE_RECORD : records
    CHOICE_RECORD ||--o| OUTCOME : produces
    COLONY ||--o{ POLICY : uses
    POLICY ||--o{ DIRECTIVE : produces
    KEEPER_ACTION }o--o| COLONY : affects
```

**OPEN:** Exact storage precision, persistence identities, action schemas and complete validation rules require source-level and runtime verification. Requirements may describe intended or deferred behavior rather than delivered behavior.

## MAW adaptation (REQ-034–036)

- Colony holds at most one WorkingMemory (three populations of two cue channels and one inhibitor), cleared on refounding.
- Simulation holds one polarity record: longest colony lifespan seen and consecutive non-improvements.
