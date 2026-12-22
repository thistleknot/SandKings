"""Two-cue recurrent working memory for a MAW, ported from brains `cortical_memory.py`.

Spec: .specs/use_cases/system_use_cases/UC-107-adapt-maw-behaviour.md (REQ-034). Task: todo #2.

Only the flat connectivity is ported: in brains, hierarchy merely tied flat once loop gain was matched.

| Stage | Mechanism | Tag |
|---|---|---|
| 1 step | three areas update together from the previous state; the cue enters the sensory area | mandatory |
| 2 read | prefrontal A/B difference, abstain below READ_MARGIN | contract |

CLOSED: hierarchical and gradient variants (no measured advantage in brains).
"""
import math

READ_MARGIN = 0.05                  # minimum prefrontal A-B difference that counts as a held cue
GAINS = (0.35, 0.45, 0.55)
LEAK, COUPLING = 0.5, 0.5


class WorkingMemory:
    """Sensory, association and prefrontal areas, each [A, B, inhibition]. Stdlib only, picklable, no RNG."""

    def __init__(self):
        self.state = [[0.0, 0.0, 0.0] for _ in GAINS]

    def step(self, cue=None):
        """Advance one tick; `cue` is "A", "B" or None."""
        previous = self.state
        updated = []
        for target, old in enumerate(previous):
            others = [v for i, v in enumerate(previous) if i != target]
            inputs = [COUPLING * sum(v[k] for v in others) for k in (0, 1)]
            if target == 0 and cue in ("A", "B"):
                inputs[0 if cue == "A" else 1] += 1.0
            inhibition = max(0.0, 0.5 * old[2] + 0.25 * (1.0 - COUPLING) * sum(v[0] + v[1] for v in others)
                             + 0.12 * (old[0] + old[1]))
            excitation = [max(0.0, min(2.0, LEAK * old[k] + (1.0 - LEAK) * math.tanh(
                GAINS[target] * old[k] + inputs[k] - 0.25 * inhibition))) for k in (0, 1)]
            updated.append([*excitation, inhibition])
        self.state = updated

    def read(self):
        """The held cue, "A" or "B", or None when neither channel leads by READ_MARGIN."""
        a, b, _ = self.state[-1]
        if abs(a - b) < READ_MARGIN:
            return None
        return "A" if a > b else "B"
