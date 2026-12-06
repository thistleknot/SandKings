"""Stdlib-only cognitive brain architecture ported from ..\\brains\\brain_llm.py (C-001).

Provides the deliberative MAW-level brain-region modules:
  SensoryEncoder, Amygdala, Oscillators, Thalamus, Workspace, Hippocampus,
  PrefrontalCortex, BasalGanglia, Cerebellum, Brainstem, and Brain.
"""

import hashlib
import math
import random
from collections import deque

DIM = 64
ACTIONS = {"N": (0, -1), "S": (0, 1), "E": (1, 0), "W": (-1, 0)}


def embed(text, dim=DIM):
    """Hashed bag-of-words embedding, L2-normalized."""
    vec = [0.0] * dim
    for tok in str(text).lower().split():
        idx = int(hashlib.md5(tok.encode()).hexdigest(), 16) % dim
        vec[idx] += 1.0
    n = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / n for v in vec]


def cosine(a, b):
    """Dot product / cosine similarity for L2-normalized vectors."""
    return sum(x * y for x, y in zip(a, b))


def _is_grid_pos(pos):
    return (
        isinstance(pos, tuple)
        and len(pos) == 2
        and isinstance(pos[0], int)
        and isinstance(pos[1], int)
    )


def hazard_cell(obs):
    """Extract adjacent hazard coordinate if present in a grid observation."""
    pos = obs.get("pos")
    if not _is_grid_pos(pos):
        return None
    for act, val in obs.get("adj", {}).items():
        if val == "hazard" and act in ACTIONS:
            dx, dy = ACTIONS[act]
            return (pos[0] + dx, pos[1] + dy)
    return None


class DefaultGridWorld:
    """Minimal deterministic grid world for standalone Brain verification."""

    actions = ACTIONS

    def __init__(self, rng):
        self.rng = rng
        self.pos = (0, 4)
        self.goal = (4, 0)
        self.walls = {(1, 1), (1, 3)}
        self.hazard = (2, 2)

    def reset(self):
        self.pos = (0, 4)
        return self.observe()

    def begin_episode(self, workspace, pfc, cue=None, broadcast="intact"):
        self.reset()
        item = cue if cue is not None else self.goal
        if broadcast == "intact":
            workspace.broadcast(item)
            pfc.set_target(workspace.read())
        elif broadcast == "blocked":
            workspace.clear()
            pfc.set_target(None)
        else:
            workspace.broadcast(item)
            pfc.set_target(item)

    def target_for(self, target):
        return target if _is_grid_pos(target) else self.goal

    def observe(self):
        x, y = self.pos
        adj = {}
        for name, (dx, dy) in ACTIONS.items():
            nx, ny = x + dx, y + dy
            if not (0 <= nx < 5 and 0 <= ny < 5):
                adj[name] = "edge"
            elif (nx, ny) in self.walls:
                adj[name] = "wall"
            elif (nx, ny) == self.hazard:
                adj[name] = "hazard"
            elif (nx, ny) == self.goal:
                adj[name] = "goal"
            else:
                adj[name] = "empty"
        dist = abs(x - self.goal[0]) + abs(y - self.goal[1])
        tokens = [f"pos-{x}-{y}"] + [f"{d}-{c}" for d, c in sorted(adj.items())]
        return {"pos": self.pos, "adj": adj, "dist": dist, "text": " ".join(tokens)}

    def step(self, action):
        dx, dy = ACTIONS.get(action, (0, 0))
        nx, ny = self.pos[0] + dx, self.pos[1] + dy
        if 0 <= nx < 5 and 0 <= ny < 5 and (nx, ny) not in self.walls:
            self.pos = (nx, ny)
        if self.pos == self.goal:
            return self.observe(), 1.0, True, "goal", action
        if self.pos == self.hazard:
            return self.observe(), -1.0, True, "hazard", action
        return self.observe(), -0.04, False, "step", action


class SensoryEncoder:
    """Occipital / temporal / parietal: raw signals -> feature vectors."""

    def __init__(self, embed_fn=None):
        self.embed_fn = embed_fn or embed

    def encode(self, obs):
        return {
            "vector": self.embed_fn(obs.get("text", "")),
            "text": obs.get("text", ""),
            "pos": obs.get("pos"),
        }


class Amygdala:
    """Salience / priority scorer: flags high-stakes cues."""

    def score(self, obs):
        s = 0.25
        adj_vals = obs.get("adj", {}).values()
        if "hazard" in adj_vals or "danger" in adj_vals:
            s += 0.45
        if "goal" in adj_vals or "exit" in adj_vals or "food" in adj_vals:
            s += 0.35
        if obs.get("dist", 99) <= 2:
            s += 0.15
        if obs.get("threat", 0.0) > 0.5:
            s += 0.25
        return min(1.0, s)


class Oscillators:
    """Neural oscillations: rhythmic excitability windows per band."""

    BANDS = {"theta": 0.05, "alpha": 0.10, "beta": 0.20, "gamma": 0.40}

    def __init__(self):
        self.phase = {b: 0.0 for b in self.BANDS}

    def tick(self):
        for b, f in self.BANDS.items():
            self.phase[b] = (self.phase[b] + f) % 1.0

    def excitability(self, band):
        return 0.5 + 0.5 * math.cos(2 * math.pi * self.phase[band])

    def gamma_gain(self):
        return self.excitability("gamma") * (
            0.5 + 0.5 * math.cos(2 * math.pi * self.phase["theta"])
        )

    def coherence(self, band):
        return 0.5 + 0.5 * math.cos(
            2 * math.pi * (self.phase[band] - self.phase["theta"])
        )


class Thalamus:
    """Route novel or terminal observations and salient hazards to memory."""

    def route(self, salience, novelty, hazard, terminal):
        routes = []
        if novelty or terminal:
            routes.append("terminal-observation" if terminal else "novel-observation")
        if hazard is not None and salience > 0.6:
            routes.append("salient-hazard")
        return routes


class Workspace:
    """Global workspace (GWT): one broadcast slot shared across modules."""

    def __init__(self):
        self.slot = None

    def broadcast(self, item):
        self.slot = item

    def read(self):
        return self.slot

    def clear(self):
        self.slot = None


class Hippocampus:
    """Episodic retrieval with consolidation into long-term prototypes."""

    def __init__(self):
        self.episodes = []
        self.long_term = {}
        self.consolidations = 0

    def store(self, vec, label, pos, reward, tag=None):
        self.episodes.append((vec, label, pos, reward, tag))

    def novelty(self, vec):
        nearest = self.retrieve(vec)
        return not nearest or nearest[0][0] < 0.85

    def retrieve(self, vec, k=1, label=None):
        scored = [
            (cosine(vec, stored), kind, pos)
            for stored, kind, pos, _, _ in self.episodes
            if label is None or kind == label
        ]
        for (kind, pos), (vector_sum, _) in self.long_term.items():
            if label is None or kind == label:
                norm = math.sqrt(cosine(vector_sum, vector_sum)) or 1.0
                scored.append((cosine(vec, vector_sum) / norm, kind, pos))
        return sorted(scored, key=lambda match: match[0], reverse=True)[:k]

    def consolidate(self):
        if not self.episodes:
            return 0
        for vec, label, pos, _, _ in self.episodes:
            key = (label, pos if label == "hazard" else None)
            vector_sum, count = self.long_term.get(key, ([0.0] * len(vec), 0))
            self.long_term[key] = ([a + b for a, b in zip(vector_sum, vec)], count + 1)
        n = len(self.episodes)
        self.episodes = []
        self.consolidations += 1
        return n


class PrefrontalCortex:
    """Working memory + planning + inhibitory gating."""

    def __init__(self, capacity=8):
        self.wm = deque(maxlen=capacity)
        self.goal = "sustain colony, optimize labor, and shape terrain safely"
        self.target = None
        self.plan = []

    def set_target(self, target):
        self.target = target

    def remember(self, obs_text, action, reward):
        self.wm.append((obs_text, action, reward))

    def gate(self, action, obs, hazard_cells, alpha_exc=1.0):
        adj = obs.get("adj", {})
        if adj.get(action) in ("wall", "edge"):
            return False
        if action not in ACTIONS or not _is_grid_pos(obs.get("pos")):
            return True
        dx, dy = ACTIONS[action]
        nxt = (obs["pos"][0] + dx, obs["pos"][1] + dy)
        if nxt in hazard_cells and alpha_exc >= 0.5:
            return False
        return True


class BasalGanglia:
    """RL policy head: Q-values + TD-error."""

    def __init__(self, alpha=0.2, gamma=0.9):
        self.q = {}
        self.alpha = alpha
        self.gamma = gamma
        self.epsilon = 0.35

    def _q(self, state, action):
        return self.q.get((state, action), 0.0)

    def select(self, state, allowed, rng):
        if rng.random() < self.epsilon:
            return rng.choice(allowed)
        return max(allowed, key=lambda a: self._q(state, a))

    def update(self, state, action, reward, next_state, done, lr_scale=1.0, actions=ACTIONS):
        act_iter = actions.keys() if isinstance(actions, dict) else actions
        target = reward if done else reward + self.gamma * max(
            self._q(next_state, a) for a in act_iter
        )
        td = target - self._q(state, action)
        self.q[(state, action)] = self._q(state, action) + self.alpha * lr_scale * td
        return td


class Cerebellum:
    """Learned forward model: predicts next state, corrects on error."""

    def __init__(self, lr=0.5):
        self.model = {}
        self.lr = lr
        self.correct = 0
        self.total = 0

    def predict(self, state, action):
        pred = self.model.get((state, action))
        if pred is None:
            if action in ACTIONS and _is_grid_pos(state):
                dx, dy = ACTIONS[action]
                return (state[0] + dx, state[1] + dy)
            return state
        if isinstance(pred, list):
            return (state[0] + round(pred[0]), state[1] + round(pred[1]))
        return pred

    def learn(self, state, action, actual_next):
        pred = self.predict(state, action)
        if _is_grid_pos(state) and _is_grid_pos(actual_next):
            err = (actual_next[0] - pred[0], actual_next[1] - pred[1])
            self.total += 1
            if err == (0, 0):
                self.correct += 1
            default_delta = list(ACTIONS[action]) if action in ACTIONS else [0, 0]
            cur = self.model.get((state, action), default_delta)
            actual_delta = (actual_next[0] - state[0], actual_next[1] - state[1])
            self.model[(state, action)] = [
                cur[i] + self.lr * (actual_delta[i] - cur[i]) for i in range(2)
            ]
            return err
        err = (0, 0) if actual_next == pred else (1, 1)
        self.total += 1
        if err == (0, 0):
            self.correct += 1
        self.model[(state, action)] = actual_next
        return err

    @property
    def accuracy(self):
        return self.correct / self.total if self.total else 0.0


class Brainstem:
    """Runtime health daemon: sleep trigger + watchdog."""

    def __init__(self, sleep_every=25):
        self.steps = 0
        self.sleep_every = sleep_every
        self.sleeps = 0
        self.watchdog_resets = 0
        self.recent_errors = deque(maxlen=20)

    def tick(self, fwd_err):
        self.steps += 1
        self.recent_errors.append(1 if fwd_err != (0, 0) else 0)
        return self.steps % self.sleep_every == 0

    def watchdog(self):
        if len(self.recent_errors) >= 20 and (
            sum(self.recent_errors) / len(self.recent_errors) > 0.6
        ):
            self.watchdog_resets += 1
            self.recent_errors.clear()
            return True
        return False


class Brain:
    """Wires brain regions into one loop: sense -> route -> act -> learn."""

    def __init__(
        self,
        seed=7,
        world=None,
        osc_enabled=True,
        flat_osc=False,
        embed_fn=None,
        hippocampus=None,
        bg=None,
        cerebellum=None,
        thalamus=None,
        brainstem=None,
    ):
        self.rng = random.Random(seed)
        self.encoder = SensoryEncoder(embed_fn=embed_fn)
        self.amygdala = Amygdala()
        self.thalamus = thalamus or Thalamus()
        self.hippocampus = hippocampus or Hippocampus()
        self.pfc = PrefrontalCortex()
        self.bg = bg or BasalGanglia()
        self.cerebellum = cerebellum or Cerebellum()
        self.brainstem = brainstem or Brainstem()
        if world is None:
            self.world = DefaultGridWorld(random.Random(f"movement:{seed}"))
        elif callable(world) and not hasattr(world, "observe"):
            self.world = world(random.Random(f"movement:{seed}"))
        else:
            self.world = world
        self.workspace = Workspace()
        self.osc = Oscillators()
        self.osc_enabled = osc_enabled and not flat_osc
        self.use_experts = osc_enabled
        self.learning = True
        self.consolidation_enabled = True
        self.hazard_hits = 0

    def target_position(self):
        return self.world.target_for(self.pfc.target)

    def _theta_expert(self, allowed):
        if hasattr(self.world, "propose_expert_action"):
            return self.world.propose_expert_action(allowed, self.pfc.target)
        target = self.target_position()
        if not _is_grid_pos(target) or not _is_grid_pos(getattr(self.world, "pos", None)):
            return None
        x, y = self.world.pos
        best, best_d = None, abs(x - target[0]) + abs(y - target[1])
        for a in allowed:
            delta = self.world.actions.get(a)
            if not (isinstance(delta, tuple) and len(delta) == 2 and isinstance(delta[0], int)):
                continue
            dx, dy = delta
            d = abs(x + dx - target[0]) + abs(y + dy - target[1])
            if d < best_d:
                best_d, best = d, a
        return best

    def _gamma_expert(self, allowed, state):
        return self.bg.select(state, allowed, self.rng)

    def _beta_expert(self, allowed):
        if self.pfc.wm:
            last_action = self.pfc.wm[-1][1]
            if last_action in allowed:
                return last_action
        return None

    def route_action(self, state, allowed):
        osc = self.osc
        proposals = {
            "theta": self._theta_expert(allowed),
            "gamma": self._gamma_expert(allowed, state),
            "beta": self._beta_expert(allowed),
        }
        votes, chosen = {}, []
        for band, action in proposals.items():
            if action is None:
                continue
            exc = osc.excitability(band) if self.osc_enabled else 1.0
            if exc < 0.3:
                continue
            w = exc * osc.coherence(band) if self.osc_enabled else 1.0
            votes[action] = votes.get(action, 0.0) + w
            chosen.append(band)
        if not votes:
            return proposals["gamma"], ["gamma-fallback"]
        return max(votes, key=lambda a: votes[a]), chosen

    def step(self):
        if self.osc_enabled:
            self.osc.tick()
        obs = self.world.observe()
        enc = self.encoder.encode(obs)
        if hasattr(self.bg, "set_context"):
            self.bg.set_context(obs, enc["vector"])
        if hasattr(self.cerebellum, "set_context"):
            self.cerebellum.set_context(obs, enc["vector"])
        mem = self.hippocampus.retrieve(enc["vector"], label="hazard")
        pos = obs.get("pos")
        state = (pos, self.pfc.target)

        theta_exc = self.osc.excitability("theta") if self.osc_enabled else 1.0
        alpha_exc = self.osc.excitability("alpha") if self.osc_enabled else 1.0

        hazards = {cell for similarity, _, cell in mem if similarity >= 0.65}
        if hasattr(self.world, "legal_actions"):
            physical = list(self.world.legal_actions(obs))
        else:
            physical = [
                a for a in self.world.actions
                if obs.get("adj", {}).get(a) not in ("wall", "edge")
            ]
        if not physical:
            physical = list(self.world.actions)
        allowed = [a for a in physical if self.pfc.gate(a, obs, hazards, alpha_exc)]
        if not allowed:
            allowed = physical

        if self.use_experts:
            action, _ = self.route_action(state, allowed)
        else:
            action = self.bg.select(state, allowed, self.rng)

        predicted = self.cerebellum.predict(pos, action)
        obs2, reward, done, event, _ = self.world.step(action)
        self.hazard_hits += int(event == "hazard")
        actual = obs2.get("pos")
        if _is_grid_pos(actual) and _is_grid_pos(predicted):
            err = (actual[0] - predicted[0], actual[1] - predicted[1])
        else:
            err = (0, 0) if actual == predicted else (1, 1)

        next_vector = self.encoder.encode(obs2)["vector"]
        if hasattr(self.bg, "set_next_context"):
            self.bg.set_next_context(obs2, next_vector)
        lr_scale = 0.3 + 0.7 * self.osc.gamma_gain() if self.osc_enabled else 1.0
        if self.learning:
            self.cerebellum.learn(pos, action, actual)
            self.bg.update(
                state,
                action,
                reward,
                (actual, self.pfc.target),
                done,
                lr_scale=lr_scale,
                actions=self.world.actions,
            )

        salience = self.amygdala.score(obs2)
        hazard = hazard_cell(obs2)
        if event == "hazard":
            hazard = obs2.get("pos")
            salience = 1.0
        novelty = self.hippocampus.novelty(next_vector)
        routes = self.thalamus.route(salience, novelty, hazard, done)
        tag = self.workspace.read()
        if theta_exc > 0.35 and routes:
            if event != "hazard" and (
                "novel-observation" in routes or "terminal-observation" in routes
            ):
                self.hippocampus.store(next_vector, event, obs2.get("pos"), reward, tag)
            if "salient-hazard" in routes:
                self.hippocampus.store(next_vector, "hazard", hazard, reward, tag)
        self.pfc.remember(obs.get("text", ""), action, reward)

        if self.brainstem.tick(err) and self.consolidation_enabled:
            self.hippocampus.consolidate()
            self.brainstem.sleeps += 1
        if self.brainstem.watchdog():
            self.pfc.wm.clear()

        return reward, done, event
