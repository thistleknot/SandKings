"""Tests for persona-blended eigenfactor projection, Growth/Stress polarity, and Feats (T17)."""

import os
import random
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SIM = os.path.join(ROOT, "sim")
if SIM not in sys.path:
    sys.path.insert(0, SIM)

import unit_facets as uf


class TestUnitTacticsFacets(unittest.TestCase):
    def test_project_from_eigen_bounds_and_determinism(self):
        rng1 = random.Random(7)
        rng2 = random.Random(7)
        d1, p1 = uf.project_from_eigen([0.8, -0.4, 0.5, 0.2], rng=rng1)
        d2, p2 = uf.project_from_eigen([0.8, -0.4, 0.5, 0.2], rng=rng2)
        self.assertEqual(d1.traits, d2.traits)
        self.assertEqual(p1.affinities, p2.affinities)
        self.assertTrue(all(0.0 <= v <= 1.0 for v in d1.traits.values()))
        self.assertTrue(all(-1.0 <= v <= 1.0 for v in p1.affinities.values()))

    def test_growth_stress_polarity_shifts(self):
        f = uf.UnitFacets()
        f.disposition.traits["bravery"] = 0.75
        f.disposition.traits["orderliness"] = 0.70
        f.add_thought("WELL_FED", 0.8, 1)
        self.assertGreater(uf.growth_stress_polarity(f), 0.0)
        grown = uf.effective_disposition(f)
        self.assertGreater(grown["bravery"], 0.75)

        f.disposition.stress = 0.9
        f.add_thought("UNDER_PRESSURE", -0.8, 2)
        self.assertLess(uf.growth_stress_polarity(f), 0.0)
        stressed = uf.effective_disposition(f)
        self.assertLess(stressed["orderliness"], 0.70)
        self.assertGreater(stressed["stress_vulnerability"], 0.50)

    def test_feats_max_two_and_roundtrip(self):
        f = uf.UnitFacets()
        self.assertTrue(f.add_feat("PHALANX"))
        self.assertTrue(f.add_feat("CHARGE"))
        self.assertFalse(f.add_feat("REACH"))
        self.assertFalse(f.add_feat("INVALID_FEAT"))
        self.assertEqual(f.feats, ("PHALANX", "CHARGE"))

        restored = uf.UnitFacets.from_dict(f.to_dict())
        self.assertEqual(restored.feats, ("PHALANX", "CHARGE"))
        self.assertEqual(len(restored.to_vector()), len(f.to_vector()))


if __name__ == "__main__":
    unittest.main()
