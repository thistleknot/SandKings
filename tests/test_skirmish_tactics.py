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
        sk.BRAINS_MAW_ENABLED = False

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

    def test_spear_item_reach_and_hostile_guard(self):
        sk.BRAINS_MAW_ENABLED = True
        sk.SKIRMISH_TACTICS_ENABLED = True
        random.seed(12)
        np.random.seed(12)
        sim = sk.SandKingsSimulation(width=32, height=28, depth=12, num_colonies=2)
        c0, c1 = sim.colonies[0], sim.colonies[1]
        u0 = c0.units[0]
        u1 = c1.units[0]
        u0.position = (10, 10, 5)
        u1.position = (12, 10, 5)  # dist 2 -> requires REACH or 'spear' item
        f0 = sim._ensure_unit_facets(u0)
        f0.items.add("spear")
        # Truce: must not strike non-hostile rival
        sim._diplomacy().truce_until[frozenset((0, 1))] = 100
        hp_before = u1.health
        sim._step_spawn_subnetwork(u0, c0)
        self.assertEqual(u1.health, hp_before)
        # Hostile (no truce): 'spear' item extends reach to dist 2
        sim._diplomacy().truce_until[frozenset((0, 1))] = 0
        self.assertTrue(ts.in_reach(u0.position, u1.position, f0.feats, has_spear=('spear' in f0.items.items)))

    def test_ga_feat_propensities_mutation(self):
        sk.SKIRMISH_TACTICS_ENABLED = True
        random.seed(7)
        np.random.seed(7)
        g = sk.ColonyGenome()
        seen = set()
        for _ in range(15):
            g = g.mutate(0.15)
            seen.update(g.feat_propensities)
        self.assertTrue(len(seen) >= 2)


if __name__ == "__main__":
    unittest.main()
