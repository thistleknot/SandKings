"""SPEC_NEAT — the NEAT core: evolve the TOPOLOGY of the maw's PEFT readout adapter while the maw-RL learns its
weights. Pure stdlib (no torch) so it unit-tests anywhere.

Increment 1 (this module): a CONNECTIVITY genome over the readout — input nodes = the M Kanerva prototypes, output
nodes = the E encoding units, connection genes = enabled (proto -> encoding) links carrying innovation numbers. The
phenotype is a boolean (E, M) MASK over the existing dense readout (built in neural_hive.MaskedReadout). NEAT evolves
which links are live; the maw-RL learns the weights on the live links. HIDDEN nodes (add_node -> a real bottleneck)
and novelty/speciation selection are Increment 2 (SPEC_NEAT NE1 add-node, NE4) — the genome API is shaped to admit
them without a rewrite.

Gated: NEAT_ENABLED default False => ColonyGenome carries no topology and the readout stays the dense nn.Linear
(battery byte-identical). The entrypoint flips it baseline-on.
"""
import random as _r
from dataclasses import dataclass, replace
from typing import Dict, List, Optional, Tuple

NEAT_ENABLED = False          # gate; entrypoint flips baseline-on (in run_tests._GATE_NAMES). Off => dense readout.

INPUT, HIDDEN, OUTPUT = 'input', 'hidden', 'output'


@dataclass(frozen=True)
class NodeGene:
    """SPEC_NEAT Structural: an immutable adapter node — its id and role (value object)."""
    id: int
    kind: str                 # INPUT | HIDDEN | OUTPUT


@dataclass(frozen=True)
class ConnGene:
    """SPEC_NEAT Structural: an immutable adapter connection; carries NO weight (RL owns weights). Toggling
    enabled produces a NEW gene (frozen)."""
    src: int
    dst: int
    innov: int
    enabled: bool = True


class NeatInnovationRegistry:
    """SPEC_NEAT Structural [service]: hands out innovation numbers, repeating the SAME number for a structurally
    identical (src, dst) so lineages across the live async population stay crossover-alignable without generations.
    Require: src != dst. Guarantee: identical (src, dst) always returns the same int."""

    HIDDEN_BASE = 1 << 20     # hidden-node ids live above any proto/encoding id (those are < ~300) so no collision

    def __init__(self) -> None:
        self._table: Dict[Tuple[int, int], int] = {}
        self._counter: int = 0
        self._node_table: Dict[int, int] = {}      # split-connection innov -> stable hidden node id (Increment 2)
        self._node_counter: int = 0

    def innovation(self, src: int, dst: int) -> int:
        if src == dst:
            raise ValueError("connection cannot be a self-loop (src == dst)")
        key = (src, dst)
        got = self._table.get(key)
        if got is None:
            got = self._counter
            self._table[key] = got
            self._counter += 1
        return got

    def node_innovation(self, split_innov: int) -> int:
        """SPEC_NEAT NE1 Increment 2: hand out a STABLE hidden-node id for splitting the connection whose innovation
        is `split_innov`, so the same split across the async population yields the same hidden id (crossover-alignable
        without generations — the connection-innovation guarantee, one level up). Guarantee: identical split_innov
        always returns the same id."""
        got = self._node_table.get(split_innov)
        if got is None:
            got = self.HIDDEN_BASE + self._node_counter
            self._node_table[split_innov] = got
            self._node_counter += 1
        return got

    def to_dict(self) -> Dict[str, object]:
        """Serialize all registry tables and counters for checkpoint persistence."""
        return {
            "table": dict(self._table),
            "counter": int(self._counter),
            "node_table": dict(self._node_table),
            "node_counter": int(self._node_counter),
        }

    def restore_dict(self, data: Dict[str, object]) -> None:
        """Restore all registry tables and counters from a serialized checkpoint dict."""
        self._table = {tuple(k): int(v) for k, v in dict(data.get("table", {})).items()}
        self._counter = int(data.get("counter", 0))
        self._node_table = {int(k): int(v) for k, v in dict(data.get("node_table", {})).items()}
        self._node_counter = int(data.get("node_counter", 0))

    @classmethod
    def from_genomes(cls, genomes: List['NeatGenome']) -> 'NeatInnovationRegistry':
        """Reconstruct a registry from surviving genomes (legacy save fallback); rejects conflicts."""
        reg = cls()
        by_innov: Dict[int, Tuple[int, int]] = {}
        max_innov = -1
        max_hid_offset = -1
        for g in genomes:
            if g is None:
                continue
            for c in g.conns:
                pair = (c.src, c.dst)
                prev_pair = by_innov.get(c.innov)
                if prev_pair is not None and prev_pair != pair:
                    raise ValueError(
                        f"conflicting NEAT innovation {c.innov}: {prev_pair} vs {pair}"
                    )
                prev_innov = reg._table.get(pair)
                if prev_innov is not None and prev_innov != c.innov:
                    raise ValueError(
                        f"conflicting NEAT pair {pair}: {prev_innov} vs {c.innov}"
                    )
                by_innov[c.innov] = pair
                reg._table[pair] = c.innov
                if c.innov > max_innov:
                    max_innov = c.innov
            for nid in g.hidden_nodes():
                if nid >= cls.HIDDEN_BASE:
                    max_hid_offset = max(max_hid_offset, nid - cls.HIDDEN_BASE)
        reg._counter = max_innov + 1
        reg._node_counter = max_hid_offset + 1
        return reg


class NeatGenome:
    """SPEC_NEAT Structural [entity]: one colony's adapter topology, mutated across reseeds. Input nodes are the M
    prototypes (ids 0..M-1), output nodes the E encoding units (ids M..M+E-1). Connections are (input -> output)
    links; `size()` (enabled conns) is the SPEC_BREATH quantity."""

    def __init__(self, n_in: int, n_out: int) -> None:
        self.n_in = int(n_in)
        self.n_out = int(n_out)
        self.nodes: Dict[int, NodeGene] = {}
        for i in range(self.n_in):
            self.nodes[i] = NodeGene(i, INPUT)
        for j in range(self.n_out):
            self.nodes[self.n_in + j] = NodeGene(self.n_in + j, OUTPUT)
        self.conns: List[ConnGene] = []
        # Increment 2 weighted bottleneck: each HIDDEN node carries an evolvable GAIN (default 1.0) that scales every
        # path through it — the mid-layer weight the plain reachability mask lacked. Learned by GA mutation (NEAT
        # style: structure AND its weights evolve); the maw-RL still learns the output readout. Empty + all-1.0 ->
        # the mask stays boolean -> byte-identical to Increment 1.
        self.node_gain: Dict[int, float] = {}

    # ---- read-only views -------------------------------------------------
    def size(self) -> int:
        """Enabled-connection count (+ hidden nodes, Increment 2) — the breathing quantity (SPEC_BREATH)."""
        return sum(1 for c in self.conns if c.enabled)

    def enabled_conns(self) -> List[ConnGene]:
        return [c for c in self.conns if c.enabled]

    def _live_pairs(self) -> set:
        return {(c.src, c.dst) for c in self.conns}

    # ---- structural mutation (evolution owns STRUCTURE) ------------------
    def add_connection(self, registry: NeatInnovationRegistry, rng=_r) -> bool:
        """SPEC_NEAT NE1: enable a fresh (input -> output) link not already present. Returns False if the graph is
        already complete (no room). The new link's WEIGHT warm-starts at 0 in the phenotype (RL grows it)."""
        live = self._live_pairs()
        if len(live) >= self.n_in * self.n_out:
            return False
        for _ in range(16):                                   # rejection-sample an unused pair
            src = rng.randrange(self.n_in)
            dst = self.n_in + rng.randrange(self.n_out)
            if (src, dst) not in live:
                self.conns.append(ConnGene(src, dst, registry.innovation(src, dst), True))
                return True
        return False

    def toggle_connection(self, rng=_r) -> bool:
        """SPEC_NEAT NE1: flip one connection's enabled bit (a frozen ConnGene -> a new one)."""
        if not self.conns:
            return False
        i = rng.randrange(len(self.conns))
        c = self.conns[i]
        self.conns[i] = replace(c, enabled=not c.enabled)
        return True

    def hidden_nodes(self) -> List[int]:
        return [n.id for n in self.nodes.values() if n.kind == HIDDEN]

    def add_node(self, registry: NeatInnovationRegistry, rng=_r) -> bool:
        """SPEC_NEAT NE1 Increment 2: SPLIT an enabled connection src->dst with a new HIDDEN node h: disable src->dst,
        add src->h and h->dst (both fresh innovations; the hidden id is STABLE per split via node_innovation). This is
        the classic NEAT add-node: it grows a bottleneck the maw-RL then learns weights across, and — because the old
        link is disabled not deleted — it is reversible and crossover-alignable. Returns False if there is no enabled
        connection to split."""
        live = [i for i, c in enumerate(self.conns) if c.enabled]
        if not live:
            return False
        i = live[rng.randrange(len(live))]
        c = self.conns[i]
        h = registry.node_innovation(c.innov)
        self.conns[i] = replace(c, enabled=False)                 # disable the split link (kept for alignment)
        self.nodes[h] = NodeGene(h, HIDDEN)
        self.node_gain[h] = 1.0                                   # born neutral (gain 1.0 -> identity split); GA tunes it
        self.conns.append(ConnGene(c.src, h, registry.innovation(c.src, h), True))
        self.conns.append(ConnGene(h, c.dst, registry.innovation(h, c.dst), True))
        return True

    def mutate_gain(self, rng=_r) -> bool:
        """SPEC_NEAT Increment 2: perturb one hidden node's bottleneck GAIN (the evolvable mid-layer weight). Step
        DERIVED from the current spread — a self-scaling jitter (|gain| * a small structural fraction), not an
        authored sigma; clamped positive so a path never flips sign via the gain alone. Returns False if no hidden."""
        hids = self.hidden_nodes()
        if not hids:
            return False
        h = hids[rng.randrange(len(hids))]
        g = self.node_gain.get(h, 1.0)
        g = g * (1.0 + (rng.random() - 0.5) / self.n_out)         # self-scaling step ~ 1/n_out (structural, derived)
        self.node_gain[h] = max(0.05, g)                          # stays positive (identity-preserving floor)
        return True


_REGISTRY = NeatInnovationRegistry()      # process-wide shared innovation registry (SPEC_NEAT Decision 3)


def registry() -> NeatInnovationRegistry:
    """The shared innovation registry — genome-level code (ColonyGenome.mutate) uses this so structurally-identical
    mutations across colonies align, without threading the sim through the genome."""
    return _REGISTRY


def reset_registry() -> None:
    """Clear the shared registry (test isolation only)."""
    global _REGISTRY
    _REGISTRY = NeatInnovationRegistry()


def snapshot_registry() -> Dict[str, object]:
    """Return a serializable snapshot of the shared NEAT innovation registry."""
    return _REGISTRY.to_dict()


def restore_registry(data: Optional[Dict[str, object]], genomes: Optional[List[NeatGenome]] = None) -> None:
    """Restore the shared NEAT innovation registry from checkpoint data or surviving genomes."""
    global _REGISTRY
    if data is not None:
        reg = NeatInnovationRegistry()
        reg.restore_dict(data)
        _REGISTRY = reg
    elif genomes:
        _REGISTRY = NeatInnovationRegistry.from_genomes(genomes)


def sparse_init(n_in: int, n_out: int, registry: NeatInnovationRegistry,
                fanin: int = None, rng=_r) -> NeatGenome:
    """A fresh NEAT genome: each output wired to `fanin` random distinct inputs — sparse, functional, room to grow.
    Default fanin is round(sqrt(n_in)) — a DERIVED sparse width (for the 256-proto readout this is 16, the Kanerva
    sparsity), not an authored constant. (The dense all-links case is only the byte-identity anchor.)"""
    g = NeatGenome(n_in, n_out)
    if fanin is None:
        fanin = round(n_in ** 0.5)
    fan = max(1, min(int(fanin), n_in))
    for j in range(n_out):
        dst = n_in + j
        for src in rng.sample(range(n_in), fan):
            g.conns.append(ConnGene(src, dst, registry.innovation(src, dst), True))
    return g


def align(a: NeatGenome, b: NeatGenome) -> Tuple[List[Tuple[ConnGene, ConnGene]], List[ConnGene], List[ConnGene]]:
    """SPEC_NEAT: innovation-number alignment for crossover/compatibility. Returns (matching pairs, only-in-a,
    only-in-b). Pure — no state."""
    ma = {c.innov: c for c in a.conns}
    mb = {c.innov: c for c in b.conns}
    matching = [(ma[i], mb[i]) for i in ma.keys() & mb.keys()]
    only_a = [ma[i] for i in ma.keys() - mb.keys()]
    only_b = [mb[i] for i in mb.keys() - ma.keys()]
    return matching, only_a, only_b


def compatibility(a: NeatGenome, b: NeatGenome) -> float:
    """SPEC_NEAT: structural distance = (disjoint + excess) / max(genes) in [0, 1], for speciation. No weight term
    (weights aren't in genes). Pure — no state. Two empty genomes are identical (distance 0)."""
    matching, only_a, only_b = align(a, b)
    n = max(len(a.conns), len(b.conns))
    if n == 0:
        return 0.0
    return (len(only_a) + len(only_b)) / n


def crossover(a: NeatGenome, fit_a: float, b: NeatGenome, fit_b: float, rng=_r) -> NeatGenome:
    """SPEC_NEAT: innovation-aligned inheritance — matching genes picked at random from either parent, disjoint/
    excess taken from the FITTER parent. Builds a NEW genome, mutates neither parent. When the two share no
    innovation numbers, this reduces to a copy of the fitter parent."""
    child = NeatGenome(a.n_in, a.n_out)
    matching, only_a, only_b = align(a, b)
    for ca, cb in matching:
        child.conns.append(ca if rng.random() < 0.5 else cb)
    disjoint = only_a if fit_a >= fit_b else only_b
    child.conns.extend(disjoint)
    # Increment 2: reconstruct HIDDEN nodes + their evolvable GAINS from the inherited connections (any endpoint id
    # >= HIDDEN_BASE is a hidden node). Gains come from whichever parent carries them (fitter parent wins ties).
    lo, hi = (a, b) if fit_a >= fit_b else (b, a)
    for c in child.conns:
        for nid in (c.src, c.dst):
            if nid >= NeatInnovationRegistry.HIDDEN_BASE and nid not in child.nodes:
                child.nodes[nid] = NodeGene(nid, HIDDEN)
                child.node_gain[nid] = lo.node_gain.get(nid, hi.node_gain.get(nid, 1.0))
    return child


def evolve_and_install(brain, parent_a: Optional[NeatGenome] = None, parent_b: Optional[NeatGenome] = None,
                       fit_a: float = 1.0, fit_b: float = 1.0, grow_to: Optional[int] = None, rng=_r) -> NeatGenome:
    """SPEC_NEAT NE1/NE4: produce a child adapter topology for `brain` and install it as the readout mask. No
    parents → sparse_init a fresh topology; one → copy it; two → innovation-aligned crossover. Then grow toward
    `grow_to` (the SPEC_BREATH-budgeted size) by add-connection. Returns the installed NeatGenome. Uses the shared
    process registry so lineages stay crossover-alignable. The maw-RL then learns the weights on the live links."""
    E, M = int(brain.readout.weight.shape[0]), int(brain.readout.weight.shape[1])
    reg = registry()
    if parent_a is None and parent_b is None:
        child = sparse_init(M, E, reg, rng=rng)
    elif parent_b is None:
        child = crossover(parent_a, fit_a, parent_a, fit_a, rng=rng)         # single parent → copy topology
    else:
        child = crossover(parent_a, fit_a, parent_b, fit_b, rng=rng)
    if grow_to is not None:
        mutate_topology(child, reg, max(0, int(grow_to) - child.size()), rng=rng)
    brain.apply_neat_genome(child)
    return child


def mutate_topology(genome: NeatGenome, registry: NeatInnovationRegistry, n_changes: int, rng=_r) -> None:
    """SPEC_NEAT NE1 (behavioral, in-place): apply `n_changes` structural mutations. `n_changes` is DERIVED from the
    SPEC_BREATH size delta (grow only as rivals shrink) — no authored mutation-rate constant. Each change is usually
    an add-connection (else a toggle); occasionally (Increment 2) an add-node. The add-node RATE is DERIVED, not
    authored: P(add-node) = 1 / (1 + size) — rarer as the topology grows, so bottlenecks appear sparingly and the
    graph doesn't explode into hidden nodes (the standard NEAT bias toward minimal structure)."""
    for _ in range(max(0, int(n_changes))):
        size = genome.size()
        if size > 0 and rng.random() < 1.0 / (1.0 + size):
            if genome.add_node(registry, rng):
                continue
        # Increment 2: with hidden nodes present, sometimes tune a bottleneck GAIN instead of adding structure —
        # DERIVED rate = hidden fraction of the graph (more bottlenecks -> more weight-tuning), no authored rate.
        hids = genome.hidden_nodes()
        if hids and rng.random() < len(hids) / (1.0 + size):
            if genome.mutate_gain(rng):
                continue
        if not genome.add_connection(registry, rng):
            genome.toggle_connection(rng)


def speciate(genomes: List[NeatGenome], threshold: Optional[float] = None) -> List[List[int]]:
    """SPEC_NEAT NE4 Increment 2: partition genomes into species by structural compatibility. Greedy: each genome
    joins the first species whose representative is within `threshold`, else founds a new one. The threshold is
    DERIVED (not authored): the MEDIAN of all pairwise compatibilities (median-bifurcation), so the cut adapts to the
    population's actual structural spread instead of a magic 3.0. Returns a list of species, each a list of indices
    into `genomes`. An empty or singleton population is one species."""
    n = len(genomes)
    if n <= 1:
        return [list(range(n))]
    if threshold is None:
        dists = [compatibility(genomes[i], genomes[j]) for i in range(n) for j in range(i + 1, n)]
        srt = sorted(dists)
        m = len(srt)
        threshold = srt[m // 2] if m % 2 else 0.5 * (srt[m // 2 - 1] + srt[m // 2])
    species: List[List[int]] = []
    reps: List[int] = []
    for i in range(n):
        placed = False
        for s, rep in enumerate(reps):
            if compatibility(genomes[i], genomes[rep]) <= threshold:
                species[s].append(i)
                placed = True
                break
        if not placed:
            reps.append(i)
            species.append([i])
    return species
