"""ML/LLM correlates for cognitive_brain.Brain (outside cognitive_brain.py per C-001).

Provides fail-soft local Ollama embedding/SLM adapters, SQLite-backed
PersistentHippocampus, PyTorch policy/forward-model heads, and EpistemicThalamus.
"""

import json
import math
import os
import sqlite3
from typing import Callable, Iterable, Optional

import torch
import torch.nn as nn

import cognitive_brain

DEFAULT_EMBED_MODEL = "embeddinggemma-2:270m"
DEFAULT_SLM_MODEL = "qwen3.5-oc:0.8b"

_QUESTION_TEMPLATES = {
    "desire": "Which colony goal should we prioritize (food, water, defense, or digging)?",
    "terrain": "Where should the spawn dig or build next?",
    "labor": "Which labor role needs more workers right now?",
}


def _l2_normalize(vec):
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [float(v) / norm for v in vec]


def _ollama_client():
    import ollama

    raw_host = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434")
    host = raw_host.replace("0.0.0.0", "127.0.0.1")
    if not host.startswith(("http://", "https://")):
        host = f"http://{host}"
    return ollama.Client(host=host)


def _default_ollama_embed(model: str, text: str) -> list[float]:
    resp = _ollama_client().embed(model=model, input=text)
    embeddings = resp.get("embeddings") if isinstance(resp, dict) else getattr(resp, "embeddings", None)
    if not embeddings:
        raise RuntimeError(f"empty embedding response from ollama for model={model}")
    return list(embeddings[0])


def _default_ollama_generate(model: str, prompt: str) -> str:
    client = _ollama_client()
    try:
        resp = client.generate(
            model=model,
            prompt=prompt,
            think=False,
            options={"temperature": 0.0, "num_predict": 48},
        )
    except TypeError:
        resp = client.generate(
            model=model,
            prompt=prompt,
            options={"temperature": 0.0, "num_predict": 48},
        )
    text = resp.get("response") if isinstance(resp, dict) else getattr(resp, "response", "")
    return str(text).strip()


class OllamaEmbedder:
    """Cached, L2-normalized local embedding correlate with deterministic offline fallback."""

    def __init__(
        self,
        model: str = DEFAULT_EMBED_MODEL,
        embed_transport: Optional[Callable[[str, str], list[float]]] = None,
        use_cache: bool = True,
        enabled: bool = False,
        fallback_dim: int = cognitive_brain.DIM,
    ):
        self.model = model
        self._transport = embed_transport or _default_ollama_embed
        self.use_cache = use_cache
        self.enabled = enabled
        self.fallback_dim = fallback_dim
        self._cache: dict[str, list[float]] = {}
        self.calls = 0
        self.cache_hits = 0

    def __call__(self, text: str) -> list[float]:
        if self.use_cache and text in self._cache:
            self.cache_hits += 1
            return self._cache[text]
        self.calls += 1
        if self.enabled:
            try:
                vec = _l2_normalize(self._transport(self.model, text))
            except Exception:
                vec = cognitive_brain.embed(text, dim=self.fallback_dim)
        else:
            vec = cognitive_brain.embed(text, dim=self.fallback_dim)
        if self.use_cache:
            self._cache[text] = vec
        return vec


class OllamaLanguageAdapter:
    """Small local SLM surface realizer and directive parser with fail-soft fallback."""

    def __init__(
        self,
        model: str = DEFAULT_SLM_MODEL,
        generate_transport: Optional[Callable[[str, str], str]] = None,
        enabled: bool = False,
    ):
        self.model = model
        self._generate = generate_transport or _default_ollama_generate
        self.enabled = enabled

    def render_question(self, slot: str, known_belief: Optional[dict] = None) -> str:
        if self.enabled:
            known_str = ", ".join(f"{k}={v}" for k, v in (known_belief or {}).items()) or "none"
            prompt = (
                f"Colony state: {known_str}. "
                f"Ask one short question about '{slot}'. Output only the question."
            )
            try:
                out = self._generate(self.model, prompt)
                if out and "?" in out:
                    return out.splitlines()[0].strip()
            except Exception:
                pass
        return _QUESTION_TEMPLATES.get(slot, f"What is the priority for {slot}?")

    def parse_answer(self, user_text: str, slot: str, allowed_values: Iterable[str]) -> Optional[str]:
        allowed = sorted(set(allowed_values))
        low = str(user_text).lower().strip()
        for val in allowed:
            if low == val.lower() or f" {val.lower()} " in f" {low} ":
                return val
        for val in allowed:
            if val.lower() in low:
                return val
        if not self.enabled:
            return None
        prompt = (
            f"Attribute: {slot}. Allowed values: {', '.join(allowed)}. "
            f"Reply: {user_text!r}. Reply with ONLY the best matching value, or UNKNOWN."
        )
        try:
            out = self._generate(self.model, prompt).lower().strip(" .\"'")
            for val in allowed:
                if val.lower() == out or val.lower() in out:
                    return val
        except Exception:
            pass
        return None


def _cosine(a, b):
    return sum(x * y for x, y in zip(a, b))


def _obs_features(obs, vec, max_candidates=12.0, max_slots=5.0):
    if obs is None:
        return list(vec) + [1.0, 1.0, 0.0, 1.0]
    cands = len(obs.get("candidates", ()))
    unk = len(obs.get("unknown_slots", ()))
    return list(vec) + [
        cands / max_candidates,
        unk / max_slots,
        1.0 if cands == 1 else 0.0,
        1.0 if unk == max_slots else 0.0,
    ]


class PersistentHippocampus:
    """SQLite-backed episodic retrieval and prototype consolidation store."""

    def __init__(self, db_path: str = ":memory:"):
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path)
        self.conn.execute(
            "CREATE TABLE IF NOT EXISTS prototypes "
            "(label TEXT NOT NULL, pos_json TEXT NOT NULL, vec_json TEXT NOT NULL, count INTEGER NOT NULL, "
            "PRIMARY KEY (label, pos_json))"
        )
        self.conn.commit()
        self.episodes = []
        self.long_term = {}
        self.consolidations = 0
        self._load_prototypes()

    def _load_prototypes(self):
        rows = self.conn.execute("SELECT label, pos_json, vec_json, count FROM prototypes").fetchall()
        for label, pos_json, vec_json, count in rows:
            pos_raw = json.loads(pos_json)
            pos = tuple(pos_raw) if isinstance(pos_raw, list) else pos_raw
            self.long_term[(label, pos)] = (json.loads(vec_json), count)

    def store(self, vec, label, pos, reward, tag=None):
        self.episodes.append((list(vec), label, pos, reward, tag))

    def novelty(self, vec):
        nearest = self.retrieve(vec)
        return not nearest or nearest[0][0] < 0.85

    def retrieve(self, vec, k=1, label=None):
        scored = [
            (_cosine(vec, stored), kind, pos)
            for stored, kind, pos, _, _ in self.episodes
            if label is None or kind == label
        ]
        for (kind, pos), (vector_sum, _) in self.long_term.items():
            if label is None or kind == label:
                norm = math.sqrt(_cosine(vector_sum, vector_sum)) or 1.0
                scored.append((_cosine(vec, vector_sum) / norm, kind, pos))
        return sorted(scored, key=lambda match: match[0], reverse=True)[:k]

    def consolidate(self):
        if not self.episodes:
            return 0
        for vec, label, pos, _, _ in self.episodes:
            key_pos = list(pos) if (label == "hazard" and isinstance(pos, tuple)) else (pos if label == "hazard" else None)
            key = (label, tuple(key_pos) if isinstance(key_pos, list) else key_pos)
            vector_sum, count = self.long_term.get(key, ([0.0] * len(vec), 0))
            new_sum = [a + b for a, b in zip(vector_sum, vec)]
            new_count = count + 1
            self.long_term[key] = (new_sum, new_count)
            self.conn.execute(
                "INSERT OR REPLACE INTO prototypes (label, pos_json, vec_json, count) VALUES (?, ?, ?, ?)",
                (label, json.dumps(key_pos), json.dumps(new_sum), new_count),
            )
        self.conn.commit()
        n = len(self.episodes)
        self.episodes = []
        self.consolidations += 1
        return n

    def close(self):
        self.conn.close()


class TorchPolicyHead:
    """2-layer MLP Q-policy head (BasalGanglia correlate) using PyTorch."""

    def __init__(self, action_names, embed_dim=64, hidden=64, lr=0.01, gamma=0.9, seed=7):
        self.action_names = list(action_names)
        self.action_to_idx = {a: i for i, a in enumerate(self.action_names)}
        self.embed_dim = embed_dim
        self.gamma = gamma
        self.epsilon = 0.35
        self.q = {}
        torch.manual_seed(seed)
        self.net = nn.Sequential(
            nn.Linear(embed_dim + 4, hidden),
            nn.ReLU(),
            nn.Linear(hidden, len(self.action_names)),
        )
        self.opt = torch.optim.Adam(self.net.parameters(), lr=lr)
        self._cur_feat = None
        self._next_feat = None

    def set_context(self, obs, vec):
        self._cur_feat = _obs_features(obs, vec)

    def set_next_context(self, obs, vec):
        self._next_feat = _obs_features(obs, vec)

    def _predict_q(self, feat):
        x = torch.tensor(feat, dtype=torch.float32).unsqueeze(0)
        return self.net(x).squeeze(0)

    def select(self, state, allowed, rng):
        if rng.random() < self.epsilon:
            return rng.choice(allowed)
        if self._cur_feat is None:
            return allowed[0]
        with torch.no_grad():
            q_vals = self._predict_q(self._cur_feat)
        return max(
            allowed,
            key=lambda a: float(q_vals[self.action_to_idx[a]]) if a in self.action_to_idx else -1e9,
        )

    def update(self, state, action, reward, next_state, done, lr_scale=1.0, actions=None):
        if self._cur_feat is None or action not in self.action_to_idx:
            return 0.0
        idx = self.action_to_idx[action]
        q_vals = self._predict_q(self._cur_feat)
        pred_q = q_vals[idx]
        with torch.no_grad():
            if done or self._next_feat is None:
                target = float(reward)
            else:
                next_q = self._predict_q(self._next_feat)
                target = float(reward) + self.gamma * float(next_q.max().item())
        td = target - float(pred_q.item())
        loss = (pred_q - target) ** 2 * float(lr_scale)
        self.opt.zero_grad()
        loss.backward()
        self.opt.step()
        self.q[(state, action)] = float(pred_q.item())
        return td


class TorchCerebellum:
    """Neural forward-model & epistemic surprise predictor."""

    def __init__(self, embed_dim=64, hidden=32, lr=0.01, seed=7, surprise_threshold=0.08):
        self.embed_dim = embed_dim
        self.surprise_threshold = surprise_threshold
        self.correct = 0
        self.total = 0
        self.last_surprise = 0.0
        torch.manual_seed(seed)
        self.net = nn.Sequential(
            nn.Linear(embed_dim + 5, hidden),
            nn.ReLU(),
            nn.Linear(hidden, 2),
            nn.Sigmoid(),
        )
        self.opt = torch.optim.Adam(self.net.parameters(), lr=lr)
        self._cur_feat = None

    def set_context(self, obs, vec):
        self._cur_feat = _obs_features(obs, vec)

    def _input_tensor(self, action):
        is_ask = 1.0 if str(action).startswith("ask:") else 0.0
        feat = (self._cur_feat or [0.0] * (self.embed_dim + 4)) + [is_ask]
        return torch.tensor(feat, dtype=torch.float32).unsqueeze(0)

    def predict(self, state, action):
        with torch.no_grad():
            _ = self.net(self._input_tensor(action)).squeeze(0)
        return state

    def learn(self, state, action, actual_next):
        self.total += 1
        actual_cands = actual_next[0] / 12.0 if isinstance(actual_next, tuple) and isinstance(actual_next[0], int) else 0.0
        actual_known = len(actual_next[1]) / 5.0 if isinstance(actual_next, tuple) and len(actual_next) > 1 and isinstance(actual_next[1], tuple) else 0.0
        pred = self.net(self._input_tensor(action)).squeeze(0)
        target = torch.tensor([actual_cands, max(0.0, 1.0 - actual_known)], dtype=torch.float32)
        loss = nn.functional.mse_loss(pred, target)
        self.last_surprise = float(loss.item())
        if self.last_surprise <= self.surprise_threshold:
            self.correct += 1
        self.opt.zero_grad()
        loss.backward()
        self.opt.step()
        return (0, 0) if self.last_surprise <= self.surprise_threshold else (1, 1)

    @property
    def accuracy(self):
        return self.correct / self.total if self.total else 0.0


class EpistemicThalamus:
    """Thalamus correlate that also routes high-surprise epistemic events."""

    def __init__(self, cerebellum=None, surprise_threshold=0.08):
        self.cerebellum = cerebellum
        self.surprise_threshold = surprise_threshold

    def route(self, salience, novelty, hazard, terminal):
        routes = []
        if novelty or terminal:
            routes.append("terminal-observation" if terminal else "novel-observation")
        if hazard is not None and salience > 0.6:
            routes.append("salient-hazard")
        if self.cerebellum is not None and self.cerebellum.last_surprise > self.surprise_threshold:
            routes.append("epistemic-surprise")
        return routes
