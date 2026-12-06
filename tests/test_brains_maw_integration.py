"""End-to-end integration tests for MAW Brains, DF facets, Box-Cox labor optimizer & Spawn sub-networks (T7)."""

import os
import pickle
import random
import sys
import unittest

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SIM = os.path.join(ROOT, "sim")
if SIM not in sys.path:
    sys.path.insert(0, SIM)

import cognitive_ml as cml
import sandkings as sk


def _seed(s=7):
    random.seed(s)
    np.random.seed(s)


class TestBrainsMawIntegration(unittest.TestCase):
    def tearDown(self):
        sk.BRAINS_MAW_ENABLED = False
        sk.BRAINS_LLM_ENABLED = False

    def test_gate_off_byte_identical(self):
        sk.BRAINS_MAW_ENABLED = False
        _seed(11)
        s1 = sk.SandKingsSimulation(num_colonies=3, dynamic_population=False)
        for _ in range(40):
            s1.step()

        _seed(11)
        s2 = sk.SandKingsSimulation(num_colonies=3, dynamic_population=False)
        for _ in range(40):
            s2.step()

        self.assertIsNone(getattr(s1, "work_pheromones", None))
        self.assertTrue(np.array_equal(s1.world.voxels, s2.world.voxels))
        self.assertTrue(np.array_equal(s1.pheromones.trails, s2.pheromones.trails))
        self.assertEqual([c.maw.food_stored for c in s1.colonies], [c.maw.food_stored for c in s2.colonies])

    def test_closed_loop_maw_optimizer_pheromone_spawn_and_pickle(self):
        sk.BRAINS_MAW_ENABLED = True
        _seed(21)
        sim = sk.SandKingsSimulation(num_colonies=3, dynamic_population=True)
        for _ in range(55):
            sim.step()

        # Verify lazy work_pheromones allocated and finite
        self.assertIsNotNone(getattr(sim, "work_pheromones", None))
        self.assertTrue(np.all(np.isfinite(sim.work_pheromones)))
        self.assertTrue(np.all(np.isfinite(sim.pheromones.trails)))

        living = [c for c in sim.colonies if c.is_alive()]
        self.assertGreater(len(living), 0)
        for col in living:
            self.assertIsNotNone(col.maw_brain_state)
            self.assertIsNotNone(col.maw_desires)
            self.assertIsNotNone(col.terrain_jobs)
            if col.units:
                self.assertIsNotNone(col.labor_assignments)
                self.assertTrue(all(getattr(u, "facets", None) is not None for u in col.units))

        # Verify pickle checkpoint round-trip
        blob = pickle.dumps(sim)
        restored = pickle.loads(blob)
        self.assertEqual(restored.step_count, sim.step_count)

        # Verify POP-6 slot scrub resets all new Colony fields
        target_cid = living[0].colony_id
        sim._deactivate_slot(target_cid)
        scrubbed = sim._colony_by_id(target_cid)
        self.assertIsNone(scrubbed.maw_brain_state)
        self.assertIsNone(scrubbed.maw_desires)
        self.assertIsNone(scrubbed.terrain_jobs)
        self.assertIsNone(scrubbed.labor_assignments)

    def test_mocked_ollama_integration(self):
        emb = cml.OllamaEmbedder(
            enabled=True,
            embed_transport=lambda m, t: [1.0 if i == 0 else 0.0 for i in range(16)],
        )
        vec = emb("dig reservoir")
        self.assertEqual(len(vec), 16)
        self.assertAlmostEqual(vec[0], 1.0)

        slm = cml.OllamaLanguageAdapter(
            enabled=True,
            generate_transport=lambda m, p: "water",
        )
        self.assertEqual(slm.parse_answer("need irrigation", "desire", ["food", "water", "digging"]), "water")

    def test_phi_diminishing_returns_and_df_cap(self):
        import labor_optimizer as lo
        # Equal +1 utility steps cost PHI x more input each time
        scale = 30.0
        r1 = scale * (lo.PHI ** 1 - 1.0)
        r2 = scale * (lo.PHI ** 2 - 1.0)
        r3 = scale * (lo.PHI ** 3 - 1.0)
        self.assertAlmostEqual(lo.phi_log_utility(r1, scale), 1.0, places=6)
        self.assertAlmostEqual(lo.phi_log_utility(r2, scale), 2.0, places=6)
        self.assertAlmostEqual(lo.phi_log_utility(r3, scale), 3.0, places=6)
        self.assertAlmostEqual((r3 - r2) / (r2 - r1), lo.PHI, places=6)

        sk.BRAINS_MAW_ENABLED = True
        _seed(31)
        sim = sk.SandKingsSimulation(num_colonies=3, dynamic_population=True)
        living = [c for c in sim.colonies if c.is_alive()]
        self.assertTrue(all(len(c.units) == sk.BRAINS_START_WORKERS for c in living))

        for _ in range(120):
            sim.step()
        for col in [c for c in sim.colonies if c.is_alive()]:
            self.assertLessEqual(len(col.units), sk.BRAINS_UNIT_CAP)
            self.assertIsNotNone(col.maw_desires)
            self.assertTrue(all(np.isfinite(col.maw_desires.resource_utility)))


if __name__ == "__main__":
    unittest.main()
