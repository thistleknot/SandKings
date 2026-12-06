"""Headless UI & observability checks for live_view and dashboard (T16)."""

import os
import sys
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SIM = os.path.join(ROOT, "sim")
if SIM not in sys.path:
    sys.path.insert(0, SIM)

import dashboard as db
import live_view as lv
import sandkings as sk


class TestUiBrainsHydro(unittest.TestCase):
    def test_palettes_and_legend_include_granary_and_shrub(self):
        pal = lv.build_voxel_palette()
        self.assertEqual(tuple(int(x) for x in pal[sk.VoxelType.GRANARY.value]), (215, 180, 90))
        self.assertIn(sk.VoxelType.GRANARY.value, lv.VOXEL_LEGEND)
        self.assertIn(sk.VoxelType.SHRUB.value, db._PALETTE)
        self.assertIn(sk.VoxelType.SHRUB_RIPE.value, db._PALETTE)
        self.assertIn(sk.VoxelType.GRANARY.value, db._PALETTE)

    def test_manager_and_dashboard_surface_brains_and_hydro(self):
        prev_maw = sk.BRAINS_MAW_ENABLED
        prev_ws = sk.BRAINS_WORKSHOPS_ENABLED
        sk.BRAINS_MAW_ENABLED = True
        sk.BRAINS_WORKSHOPS_ENABLED = True
        try:
            sim = sk.SandKingsSimulation(width=24, height=20, depth=10, num_colonies=2)
            for _ in range(5):
                sim.step()
            entries = lv.build_manager_entries(sim, 0)
            self.assertTrue(any("noosphere:" in txt for txt, _ in entries))
            snap = db.build_state(sim)
            self.assertIn("brains_goal", snap["colonies"][0])
            self.assertIn("brood_organs", snap["colonies"][0])
            self.assertIn("terrain_jobs", snap["colonies"][0])
        finally:
            sk.BRAINS_MAW_ENABLED = prev_maw
            sk.BRAINS_WORKSHOPS_ENABLED = prev_ws


if __name__ == "__main__":
    unittest.main()
