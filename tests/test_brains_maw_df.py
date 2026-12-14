"""End-to-end tests for Masked Spawn <-> MAW Standing Orders <-> Cross-Gen GA (T20)."""

import os
import random
import sys
import unittest

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SIM = os.path.join(ROOT, "sim")
if SIM not in sys.path:
    sys.path.insert(0, SIM)

import sandkings as sk


class TestBrainsMawDf(unittest.TestCase):
    def tearDown(self):
        sk.BRAINS_MAW_ENABLED = False
        sk.BRAINS_WORKSHOPS_ENABLED = False
        sk.SKIRMISH_TACTICS_ENABLED = False

    def test_gate_off_byte_identical(self):
        sk.BRAINS_MAW_ENABLED = False
        sk.SKIRMISH_TACTICS_ENABLED = False
        random.seed(19)
        np.random.seed(19)
        s1 = sk.SandKingsSimulation(width=32, height=28, depth=12, num_colonies=2)
        for _ in range(25):
            s1.step()

        random.seed(19)
        np.random.seed(19)
        s2 = sk.SandKingsSimulation(width=32, height=28, depth=12, num_colonies=2)
        for _ in range(25):
            s2.step()
        self.assertTrue(np.array_equal(s1.world.voxels, s2.world.voxels))
        self.assertEqual([len(c.units) for c in s1.colonies], [len(c.units) for c in s2.colonies])

    def test_masked_spawn_tactics_and_ga_inheritance(self):
        sk.BRAINS_MAW_ENABLED = True
        sk.BRAINS_WORKSHOPS_ENABLED = True
        sk.SKIRMISH_TACTICS_ENABLED = True
        random.seed(23)
        np.random.seed(23)

        sim = sk.SandKingsSimulation(width=36, height=30, depth=14, num_colonies=3, dynamic_population=True)
        for _ in range(45):
            sim.step()

        living = [c for c in sim.colonies if c.is_alive()]
        self.assertGreater(len(living), 0)
        for col in living:
            for u in col.units:
                self.assertIsNotNone(getattr(u, "facets", None))
                self.assertTrue(hasattr(u, "stamina"))

        # Verify cross-generation GA inheritance of SpawnSubnetwork & eigen_4d
        living[0].genome.eigen_4d = (0.6, -0.3, 0.2, 0.1)
        sim._deactivate_slot(2)
        sim._respawn_colony(2)
        respawned = sim._colony_by_id(2)
        self.assertIsNotNone(respawned)
        self.assertTrue(hasattr(respawned.genome, "eigen_4d"))
        nets = getattr(sim, "_spawn_subnetworks", {})
        self.assertTrue(any(k == 2 or (isinstance(k, tuple) and k[0] == 2) for k in nets))

    def test_maw_flavor_venom_and_50_cap(self):
        sk.BRAINS_MAW_ENABLED = True
        sk.SKIRMISH_TACTICS_ENABLED = True
        self.assertEqual(sk.BRAINS_UNIT_CAP, 49)
        self.assertEqual(sk.BRAINS_MAX_COLONIES, 5)
        random.seed(7)
        np.random.seed(7)
        sim = sk.SandKingsSimulation(width=32, height=28, depth=12, num_colonies=2)
        sim.colonies[0].genome.maw_flavor = "VENOM_SECRET"
        u0 = sim.colonies[0].units[0]
        u0.facets = None
        f0 = sim._ensure_unit_facets(u0)
        self.assertIn("VENOM_SECRET", f0.feats)

    def test_logistics_inheritance_fraction_and_cultural_transfer(self):
        import labor_optimizer as lo
        import spawn_subnetwork as ss

        desires = lo.MawDesires(colony_id=0)
        before_bias = float(desires.labor_bias[lo.LABOR_ROLES.index("mining")])
        desires.record_realized_delivery("mining", 4.0, steps_elapsed=2)
        self.assertGreater(float(desires.labor_bias[lo.LABOR_ROLES.index("mining")]), before_bias)
        self.assertIn("mining", desires.realized_productivity)

        p1 = ss.SpawnSubnetwork(seed=7, caste="copper")
        p1.w2 = p1.w2 + 0.4
        c_pure = ss.SpawnSubnetwork.mutate_from_parents(p1, rate=0.0, inheritance_fraction=0.0)
        c_full = ss.SpawnSubnetwork.mutate_from_parents(p1, rate=0.0, inheritance_fraction=1.0)
        self.assertTrue(np.allclose(c_pure.w2, p1.prior_w2))
        self.assertTrue(np.allclose(c_full.w2, p1.w2))

        sk.TONGUE_ENABLED = True
        sim = sk.SandKingsSimulation(width=32, height=28, depth=12, num_colonies=2)
        xp = sim._cultural_tech_transfer(sim.colonies[0], sim.colonies[1], "masonry")
        self.assertGreater(xp, 0.0)


if __name__ == "__main__":
    unittest.main()
