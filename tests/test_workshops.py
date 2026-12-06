"""Tests for Zerg-style Brood-Organ workshops in sim/workshops.py (T9)."""

import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SIM = os.path.join(ROOT, "sim")
if SIM not in sys.path:
    sys.path.insert(0, SIM)

import unit_facets as uf
import workshops as ws


class TestWorkshops(unittest.TestCase):
    def test_place_organ_and_cap(self):
        organs = []
        self.assertIsNotNone(ws.place_organ(organs, "tool_gland", (5, 5, 1)))
        self.assertIsNone(ws.place_organ(organs, "tool_gland", (6, 5, 1)))  # duplicate type
        self.assertIsNotNone(ws.place_organ(organs, "hydro_siphon", (6, 5, 1)))
        self.assertIsNotNone(ws.place_organ(organs, "morph_chamber", (7, 5, 1)))
        self.assertEqual(len(organs), 3)

    def test_tend_tool_gland_siphon_and_morph_chamber(self):
        facets = uf.UnitFacets()
        ore = {"copper": 2, "gold": 0}
        wood, bone = 3, 1

        gland = ws.BroodOrgan("tool_gland", (4, 4, 1))
        # Two tends reach charge 1.0 and craft 'pick' for 'dig' goal
        ev1, wood, bone, _ = ws.tend_organ(gland, facets, ore, wood, bone, goal_tag="dig")
        self.assertIsNone(ev1)
        ev2, wood, bone, _ = ws.tend_organ(gland, facets, ore, wood, bone, goal_tag="dig")
        self.assertEqual(ev2, "pick")
        self.assertIn("pick", facets.items.items)
        self.assertEqual(ore["copper"], 1)

        # Next cycle with goal='food' crafts 'axe'
        ws.tend_organ(gland, facets, ore, wood, bone, goal_tag="food")
        ev4, wood, bone, _ = ws.tend_organ(gland, facets, ore, wood, bone, goal_tag="food")
        self.assertEqual(ev4, "axe")
        self.assertIn("axe", facets.items.items)

        siphon = ws.BroodOrgan("hydro_siphon", (5, 4, 1))
        ws.tend_organ(siphon, facets, ore, wood, bone)
        ev_s, _, _, lift = ws.tend_organ(siphon, facets, ore, wood, bone)
        self.assertEqual(ev_s, "siphon_pulse")
        self.assertGreater(lift, 0.0)

        morph = ws.BroodOrgan("morph_chamber", (6, 4, 1))
        ws.tend_organ(morph, facets, ore, wood, bone, goal_tag="water")
        ev_m, _, _, _ = ws.tend_organ(morph, facets, ore, wood, bone, goal_tag="water")
        self.assertEqual(ev_m, "morph:operate_pump")
        self.assertGreater(facets.preferences.affinities["waterworks"], 0.0)

        rt = ws.deserialize_organs(ws.serialize_organs([gland, siphon, morph]))
        self.assertEqual(len(rt), 3)
        self.assertEqual(rt[0].produced, 2)


if __name__ == "__main__":
    unittest.main()
