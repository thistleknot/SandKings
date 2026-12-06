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


if __name__ == "__main__":
    unittest.main()
