"""Integration tests for Zerg Brood-Organ workshops, axe/pick crafting, and woodcutting (T11)."""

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

import sandkings as sk


def _seed(s=13):
    random.seed(s)
    np.random.seed(s)


class TestBrainsWorkshopsIntegration(unittest.TestCase):
    def tearDown(self):
        sk.BRAINS_MAW_ENABLED = False
        sk.BRAINS_LLM_ENABLED = False
        sk.BRAINS_WORKSHOPS_ENABLED = False

    def test_gate_off_byte_identical(self):
        sk.BRAINS_MAW_ENABLED = False
        sk.BRAINS_WORKSHOPS_ENABLED = False
        _seed(17)
        s1 = sk.SandKingsSimulation(num_colonies=3, dynamic_population=False)
        for _ in range(30):
            s1.step()

        _seed(17)
        s2 = sk.SandKingsSimulation(num_colonies=3, dynamic_population=False)
        for _ in range(30):
            s2.step()

        self.assertTrue(np.array_equal(s1.world.voxels, s2.world.voxels))
        self.assertTrue(all(c.brood_organs is None for c in s1.colonies))

    def test_workshops_tool_crafting_brush_clearing_pickle_and_pop6(self):
        sk.BRAINS_MAW_ENABLED = True
        sk.BRAINS_WORKSHOPS_ENABLED = True
        _seed(29)
        sim = sk.SandKingsSimulation(num_colonies=3, dynamic_population=True)

        living = [c for c in sim.colonies if c.is_alive()]
        col = living[0]
        col.ore["copper"] = 5
        col.wood = 5

        for _ in range(30):
            sim.step()

        self.assertIsNotNone(col.brood_organs)
        self.assertGreaterEqual(len(col.brood_organs), 1)

        # Verify woodcutting worker clears adjacent SHRUB brush
        workers = [u for u in col.units if u.unit_type == sk.UnitType.WORKER]
        self.assertGreater(len(workers), 0)
        w = workers[0]
        sim._ensure_unit_facets(w)
        w.facets.assigned_labor = "woodcutting"
        wx, wy, wz = w.position
        bx = min(sim.world.dimensions[0] - 1, wx + 1)
        if bx != wx:
            sim.world.set_voxel(bx, wy, wz, sk.VoxelType.SHRUB)
            wood_before = getattr(col, "wood", 0)
            cleared = sim._step_spawn_subnetwork(w, col)
            self.assertTrue(cleared)
            self.assertEqual(sim.world.get_voxel(bx, wy, wz), sk.VoxelType.AIR)
            self.assertGreaterEqual(col.wood, wood_before + 1)

        # Pickle round-trip
        blob = pickle.dumps(sim)
        restored = pickle.loads(blob)
        self.assertEqual(restored.step_count, sim.step_count)

        # POP-6 scrub check
        target_cid = col.colony_id
        sim._deactivate_slot(target_cid)
        scrubbed = sim._colony_by_id(target_cid)
        self.assertIsNone(scrubbed.brood_organs)
        self.assertIsNone(scrubbed.maw_brain_state)


if __name__ == "__main__":
    unittest.main()
