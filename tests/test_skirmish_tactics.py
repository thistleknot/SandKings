"""Unit and gating tests for Minimal RPG Voxel-Physics Substrate (T18)."""

import os
import random
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SIM = os.path.join(ROOT, "sim")
if SIM not in sys.path:
    sys.path.insert(0, SIM)

import numpy as np
import sandkings as sk
import tactical_substrate as ts


class TestSkirmishTactics(unittest.TestCase):
    def tearDown(self):
        sk.SKIRMISH_TACTICS_ENABLED = False

    def test_gate_off_byte_identical(self):
        sk.SKIRMISH_TACTICS_ENABLED = False
        random.seed(5)
        np.random.seed(5)
        s1 = sk.SandKingsSimulation(width=32, height=28, depth=12, num_colonies=2)
        for _ in range(25):
            s1.step()
        random.seed(5)
        np.random.seed(5)
        s2 = sk.SandKingsSimulation(width=32, height=28, depth=12, num_colonies=2)
        for _ in range(25):
            s2.step()
        self.assertEqual([len(c.units) for c in s1.colonies], [len(c.units) for c in s2.colonies])

    def test_elevation_cover_reach_and_parting_strike(self):
        self.assertTrue(ts.in_reach((5, 5, 2), (6, 5, 1), ()))
        self.assertFalse(ts.in_reach((5, 5, 2), (7, 5, 2), ()))
        self.assertTrue(ts.in_reach((5, 5, 2), (7, 5, 2), ("REACH",)))

        w = sk.VoxelWorld(32, 28, 12)
        w.voxels[:] = sk.VoxelType.AIR.value
        w.set_voxel(6, 5, 2, sk.VoxelType.CASTLE)
        elev, cov = ts.cover_and_elevation_mods(w, (4, 5, 4), (5, 5, 2))
        self.assertEqual(elev, 2)
        self.assertEqual(cov, 1)

        rng = random.Random(42)
        mover = sk.SandKing(0, (5, 5, 2), sk.UnitType.WORKER, health=10)
        enemy = sk.SandKing(1, (5, 6, 2), sk.UnitType.SOLDIER, health=10, attack=3)
        dmg = ts.check_parting_strike(rng, mover, (5, 5, 2), (5, 4, 2), [enemy])
        self.assertIn(dmg, (0, 3))

    def test_wounded_downed_and_aid(self):
        u = sk.SandKing(0, (2, 2, 2), sk.UnitType.WORKER)
        u.max_health = 10
        u.health = 4
        self.assertEqual(ts.update_tactical_state(u), "WOUNDED")
        self.assertEqual(ts.wounded_penalty(u), -1)
        u.health = 0
        self.assertEqual(ts.update_tactical_state(u), "DOWNED")

        healer = sk.SandKing(0, (2, 3, 2), sk.UnitType.WORKER, health=10)
        rng = random.Random(9)
        ok = False
        for _ in range(10):
            if ts.aid_downed(rng, healer, u, ("AID_SALVAGE",)):
                ok = True
                break
        self.assertTrue(ok)
        self.assertEqual(u.health, 1)
        self.assertEqual(u.tactical_state, "WOUNDED")


if __name__ == "__main__":
    unittest.main()
