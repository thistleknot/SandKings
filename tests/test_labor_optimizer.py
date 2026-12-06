"""Tests for sim/unit_facets.py and sim/labor_optimizer.py (T4)."""

import os
import sys
import unittest

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SIM = os.path.join(ROOT, "sim")
if SIM not in sys.path:
    sys.path.insert(0, SIM)

import labor_optimizer as lo
import tech
import unit_facets as uf


class TestLaborOptimizer(unittest.TestCase):
    def test_box_cox_skewed_negative_and_constant(self):
        skewed = np.array([1.0, 2.0, 4.0, 16.0, 64.0, 256.0])
        bc, lam = lo.box_cox_transform(skewed)
        self.assertTrue(np.all(np.isfinite(bc)))
        self.assertGreaterEqual(lam, -2.0)
        self.assertLessEqual(lam, 2.0)

        neg = np.array([-5.0, -1.0, 0.0, 3.0, 12.0])
        bc_neg, _ = lo.box_cox_transform(neg)
        z_neg = lo.normal_standardize(bc_neg)
        self.assertTrue(np.all(np.isfinite(z_neg)))
        self.assertAlmostEqual(float(np.mean(z_neg)), 0.0, places=6)

        const = np.array([3.5, 3.5, 3.5, 3.5])
        bc_const, lam_const = lo.box_cox_transform(const)
        z_const = lo.normal_standardize(bc_const)
        self.assertEqual(lam_const, 1.0)
        self.assertTrue(np.all(z_const == 0.0))

    def test_per_maw_desire_shift_changes_assignments(self):
        u0 = uf.UnitFacets()
        u0.skills.practice("mining", 0.9)
        u0.items.add("pick")

        u1 = uf.UnitFacets()
        u1.skills.practice("operate_pump", 0.8)
        u1.items.add("bucket")
        u1.preferences.affinities["waterworks"] = 0.9

        u2 = uf.UnitFacets()
        u2.skills.practice("combat", 0.85)
        u2.items.add("spear")
        u2.disposition.traits["bravery"] = 0.9

        units = [u0, u1, u2]
        desires = lo.MawDesires(colony_id=0)
        desires.set_goal("balanced")
        assign_bal = lo.optimize_labors(units, desires)
        self.assertEqual(assign_bal[0], "mining")
        self.assertEqual(assign_bal[1], "operate_pump")
        self.assertEqual(assign_bal[2], "combat")

        # Shift MAW desire strongly to food with tight mining quota=0
        desires_food = lo.MawDesires(colony_id=1)
        desires_food.set_goal("food")
        assign_food = lo.optimize_labors(units, desires_food, quotas={"mining": 0, "combat": 0, "operate_pump": 0})
        self.assertTrue(all(role in ("farming", "foraging", "masonry", "haul_water", "crafting") for role in assign_food.values()))

    def test_facets_roundtrip_and_thoughts(self):
        u = uf.UnitFacets()
        u.practice("masonry", 0.35)
        self.assertGreaterEqual(u.skills.tier("masonry"), 2)
        u.add_thought("DAMP_WARNING", -0.5, step=12)
        self.assertGreater(u.disposition.stress, 0.0)
        rt = uf.UnitFacets.from_dict(u.to_dict())
        self.assertAlmostEqual(rt.skills.get("masonry"), u.skills.get("masonry"))
        self.assertEqual(len(rt.thoughts), 1)

    def test_axe_woodcutting_and_native_recipes(self):
        self.assertIn("woodcutting", uf.LABOR_ROLES)
        self.assertIn("axe", tech.NATIVE_TOOL_RECIPES)
        self.assertIn("pick", tech.NATIVE_TOOL_RECIPES)

        u_chop = uf.UnitFacets()
        u_chop.skills.practice("woodcutting", 0.85)
        u_chop.items.add("axe")
        u_chop.preferences.affinities["outdoors"] = 0.8

        u_mine = uf.UnitFacets()
        u_mine.skills.practice("mining", 0.85)
        u_mine.items.add("pick")

        desires = lo.MawDesires(colony_id=0)
        assign = lo.optimize_labors([u_chop, u_mine], desires)
        self.assertEqual(assign[0], "woodcutting")
        self.assertEqual(assign[1], "mining")


if __name__ == "__main__":
    unittest.main()
