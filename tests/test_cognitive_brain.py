"""Tests for sim/cognitive_brain.py and sim/cognitive_ml.py (T3)."""

import ast
import os
import random
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SIM = os.path.join(ROOT, "sim")
if SIM not in sys.path:
    sys.path.insert(0, SIM)

import cognitive_brain as cb
import cognitive_ml as cml


class _StubWorld:
    """FR-S08 stub world with custom action set."""

    actions = {"DIG": (0, 0), "FORAGE": (1, 0), "PUMP": (0, 1)}

    def __init__(self):
        self.pos = (2, 2)
        self.steps = 0

    def target_for(self, target):
        return (3, 2)

    def legal_actions(self, obs):
        return ["DIG", "FORAGE", "PUMP"]

    def propose_expert_action(self, allowed, target):
        return "DIG" if "DIG" in allowed else allowed[0]

    def observe(self):
        return {
            "pos": self.pos,
            "adj": {"DIG": "empty", "FORAGE": "food", "PUMP": "empty"},
            "dist": 1,
            "text": f"step-{self.steps} food-near",
        }

    def step(self, action):
        self.steps += 1
        return self.observe(), 0.25, False, "work", action


class TestCognitiveBrain(unittest.TestCase):
    def test_cognitive_brain_stdlib_only(self):
        path = os.path.join(SIM, "cognitive_brain.py")
        with open(path, "r", encoding="utf-8") as fh:
            tree = ast.parse(fh.read(), filename=path)
        allowed_stdlib = {"hashlib", "math", "random", "collections"}
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imported.add(alias.name.split(".")[0])
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module.split(".")[0])
        self.assertTrue(imported.issubset(allowed_stdlib), f"Unexpected imports: {imported}")

    def test_brain_with_stub_world_frs08(self):
        brain = cb.Brain(seed=11, world=_StubWorld())
        for _ in range(25):
            r, done, ev = brain.step()
            self.assertFalse(done)
            self.assertEqual(ev, "work")
            self.assertAlmostEqual(r, 0.25)
        self.assertGreaterEqual(brain.brainstem.sleeps, 1)

    def test_offline_embedder_and_language_adapter(self):
        emb = cml.OllamaEmbedder(enabled=False)
        v1 = emb("dig reservoir near water")
        v2 = emb("dig reservoir near water")
        self.assertEqual(len(v1), cb.DIM)
        self.assertEqual(v1, v2)
        self.assertEqual(emb.cache_hits, 1)

        # Enabled=True with failing transport must fail-soft to deterministic BoW
        emb_fail = cml.OllamaEmbedder(
            enabled=True,
            embed_transport=lambda m, t: (_ for _ in ()).throw(RuntimeError("offline")),
        )
        self.assertEqual(len(emb_fail("dike")), cb.DIM)

        slm = cml.OllamaLanguageAdapter(enabled=False)
        q = slm.render_question("desire")
        self.assertIn("?", q)
        self.assertEqual(slm.parse_answer("prioritize water works", "desire", ["food", "water", "digging"]), "water")

    def test_persistent_hippocampus_and_torch_correlates(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = os.path.join(tmpdir, "hippo.db")
            h1 = cml.PersistentHippocampus(db_path=db_path)
            vec = cb.embed("damp stone hazard")
            h1.store(vec, "hazard", (3, 4), -1.0, tag="dig")
            self.assertEqual(h1.consolidate(), 1)
            h1.close()

            h2 = cml.PersistentHippocampus(db_path=db_path)
            hits = h2.retrieve(vec, k=1, label="hazard")
            self.assertEqual(len(hits), 1)
            self.assertGreater(hits[0][0], 0.99)
            h2.close()

        bg = cml.TorchPolicyHead(["DIG", "FORAGE", "PUMP"], embed_dim=cb.DIM)
        cereb = cml.TorchCerebellum(embed_dim=cb.DIM)
        thal = cml.EpistemicThalamus(cerebellum=cereb)
        obs = {"candidates": [1, 2], "unknown_slots": ["a"]}
        vec = cb.embed("forage food")
        bg.set_context(obs, vec)
        bg.set_next_context(obs, vec)
        act = bg.select((0, 0), ["DIG", "FORAGE", "PUMP"], random.Random(3))
        td = bg.update((0, 0), act, 1.0, (0, 1), False)
        self.assertIsInstance(td, float)
        cereb.set_context(obs, vec)
        cereb.learn((0, 0), act, (1, ("a",)))
        routes = thal.route(0.8, True, (1, 1), False)
        self.assertIn("novel-observation", routes)


if __name__ == "__main__":
    unittest.main()
