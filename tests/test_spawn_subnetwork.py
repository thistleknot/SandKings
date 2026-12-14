"""Tests for sim/spawn_subnetwork.py (T5)."""

import os
import sys
import unittest

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SIM = os.path.join(ROOT, "sim")
if SIM not in sys.path:
    sys.path.insert(0, SIM)

import spawn_subnetwork as ss


class _DummySkills:
    def get(self, role):
        return 0.5 if role == "mining" else 0.0


class _DummyItems:
    def bonus_for(self, role):
        return 0.2 if role == "mining" else 0.0


class _DummyDisp:
    stress = 0.1
    traits = {"bravery": 0.6}


class _DummyFacets:
    skills = _DummySkills()
    items = _DummyItems()
    disposition = _DummyDisp()


class TestSpawnSubnetwork(unittest.TestCase):
    def test_deterministic_forward_and_zero_nan(self):
        net1 = ss.SpawnSubnetwork(seed=42)
        net2 = ss.SpawnSubnetwork(seed=42)
        trails = np.zeros((8, 8, 4, 2, 4), dtype=np.float32)
        work_plane = np.zeros((8, 8, 4, 2), dtype=np.float32)
        work_plane[4, 3, 1, 0] = 1.5

        p_feat = ss.sense_local_pheromones(trails, work_plane, (3, 3, 1), colony_id=0)
        self.assertEqual(p_feat[13], 1.0)
        self.assertEqual(p_feat[14], 0.0)

        facets = _DummyFacets()
        x1 = net1.encode_input(p_feat, [1.0, 0.2, 0.0, 0.0, 0.0], "mining", facets)
        x2 = net2.encode_input(p_feat, [1.0, 0.2, 0.0, 0.0, 0.0], "mining", facets)
        st1 = ss.AppendageState()
        st2 = ss.AppendageState()
        out1 = net1.forward(x1, st1)
        out2 = net2.forward(x2, st2)
        self.assertTrue(np.allclose(out1, out2))
        self.assertTrue(np.all(np.isfinite(out1)))

        # Extreme NaN/Inf resilience
        bad_x = np.full(ss.SPAWN_INPUT_DIM, np.nan, dtype=np.float32)
        bad_x[0] = np.inf
        out_bad = net1.forward(bad_x, st1)
        self.assertTrue(np.all(np.isfinite(out_bad)))

    def test_emit_and_local_update(self):
        trails = np.zeros((6, 6, 3, 2, 4), dtype=np.float32)
        work_plane = np.zeros((6, 6, 3, 2), dtype=np.float32)
        ss.emit_task_pheromone(trails, work_plane, (2, 2, 1), 0, "mining", strength=0.8)
        self.assertAlmostEqual(float(work_plane[2, 2, 1, 0]), 0.8, places=5)
        ss.emit_task_pheromone(trails, work_plane, (2, 2, 1), 0, "foraging", strength=0.5)
        self.assertAlmostEqual(float(trails[2, 2, 1, 0, 0]), 0.5, places=5)

        net = ss.SpawnSubnetwork(seed=9)
        st = ss.AppendageState()
        x = np.ones(ss.SPAWN_INPUT_DIM, dtype=np.float32) * 0.2
        net.forward(x, st)
        w_before = net.w2.copy()
        net.update_local(st, reward=0.9)
        self.assertFalse(np.allclose(w_before, net.w2))

    def test_legal_action_mask_and_ga_inheritance(self):
        net1 = ss.SpawnSubnetwork(seed=11)
        net2 = ss.SpawnSubnetwork(seed=22)
        child = ss.SpawnSubnetwork.mutate_from_parents(net1, net2, rng=np.random.default_rng(3))
        self.assertEqual(child.w1.shape, net1.w1.shape)

        mask = ss.legal_action_mask(is_worker=False, has_enemy_in_reach=False, has_downed_adj=False)
        out = np.array([0.8, 0.0, 0.9, 0.9, 0.9, 0.9], dtype=np.float32)
        step, verb = ss.select_masked_action(out, mask)
        self.assertEqual(step, (1, 0, 0))
        self.assertIn(verb, ("STEP", "BRACE"))

        mask_atk = ss.legal_action_mask(is_worker=False, has_enemy_in_reach=True, can_charge=True)
        _, verb_atk = ss.select_masked_action(out, mask_atk)
        self.assertEqual(verb_atk, "CHARGE")

    def test_caste_32_aligned_bins_lora_and_nous_net(self):
        for caste, (lo, hi) in (("copper", (64, 160)), ("silver", (128, 192)),
                                ("manager", (256, 512)), ("gold", (256, 768))):
            net = ss.SpawnSubnetwork(seed=5, caste=caste, lora_rank=2)
            p = net.param_count()
            self.assertGreaterEqual(p, lo)
            self.assertLessEqual(p, hi)
            st = ss.AppendageState()
            x = np.ones(ss.SPAWN_INPUT_DIM, dtype=np.float32) * 0.1
            out = net.forward(x, st)
            self.assertEqual(out.shape, (ss.SPAWN_OUTPUT_DIM,))
            net.update_local(st, reward=0.8)
            self.assertIsNotNone(st.lora_a)

        nous = ss.MawNoosphereNet(obs_dim=39, param_budget=3584, seed=7)
        np_cnt = nous.param_count()
        self.assertGreaterEqual(np_cnt, 3072)
        self.assertLessEqual(np_cnt, 4096)
        self.assertEqual(nous.hidden_dim % 32, 0)

        xb = np.ones((4, net.in_dim), dtype=np.float32) * 0.1
        yb = ss.batch_forward_caste(xb, net.w1, net.b1, net.w2, net.b2)
        self.assertEqual(yb.shape, (4, ss.SPAWN_OUTPUT_DIM))
        self.assertTrue(np.all(np.isfinite(yb)))
        self.assertAlmostEqual(ss.trivium_target(1.0, 0.5, 0.0, (0.34, 0.33, 0.33)), 0.505, places=5)

    def test_polars_mmap_bottom_up_caste_batch(self):
        import tempfile
        import mmap_bridge as mb

        rows = [
            {"caste": "nous", "reward": 0.5},
            {"caste": "copper", "reward": 0.1},
            {"caste": "gold", "reward": 0.3},
            {"caste": "silver", "reward": 0.2},
        ]
        ordered = mb.order_rows_lowest_caste_first(rows)
        self.assertEqual([r["caste"] for r in ordered], ["copper", "silver", "gold", "nous"])
        df = mb.build_polars_state_frame(rows)
        self.assertEqual(df["caste"].to_list(), ["copper", "silver", "gold", "nous"])

        # Deterministic seasonal weather manifold (Flood=0, Growth=1, Dust=2, Chill=3)
        s0, r0, t0, idx0 = mb.weather_manifold(0)
        s2, r2, t2, idx2 = mb.weather_manifold(800)
        self.assertEqual((idx0, idx2), (0, 2))
        self.assertGreater(r0, r2)
        self.assertEqual(mb.weather_manifold(0), mb.weather_manifold(1600))

        net = ss.SpawnSubnetwork(seed=5, caste="silver", lora_rank=2)
        x = np.ones((4, net.in_dim), dtype=np.float32) * 0.2
        r = np.array([0.1, 0.2, 0.3, 0.5], dtype=np.float32)
        with tempfile.NamedTemporaryFile(suffix=".mmap", delete=False) as tf:
            mpath = tf.name
        try:
            out = mb.run_mmap_caste_batch(mpath, x, r, net.w1, net.b1, net.w2, net.b2)
            self.assertEqual(out.shape, (4, ss.SPAWN_OUTPUT_DIM))
            self.assertTrue(np.all(np.isfinite(out)))
            out_n = mb.run_mmap_caste_n_steps(
                mpath, 5, x, r, net.w1, net.b1, net.w2, net.b2, lr=0.01
            )
            self.assertEqual(out_n.shape, (4, ss.SPAWN_OUTPUT_DIM))
            self.assertTrue(np.all(np.isfinite(out_n)))
        finally:
            if os.path.exists(mpath):
                os.unlink(mpath)


if __name__ == "__main__":
    unittest.main()
