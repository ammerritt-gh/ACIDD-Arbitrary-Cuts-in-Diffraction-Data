"""Tests for the CrysAlisPro .par reader and crystal helpers."""

import unittest
from pathlib import Path

import numpy as np

from arby_cut.models.crystal import UnitCell, b_matrix
from arby_cut.models.par_reader import cell_from_ub, read_par

PAR_PATH = Path(__file__).resolve().parents[1] / "data" / "TaSe2_2_0002_0035_cracker.par"


class TestParReader(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not PAR_PATH.exists():
            raise unittest.SkipTest(f"missing sample .par: {PAR_PATH}")
        cls.par = read_par(PAR_PATH)

    def test_cell(self):
        a, b, c, al, be, ga = self.par.cell.as_tuple()
        self.assertAlmostEqual(a, 3.42978, places=4)
        self.assertAlmostEqual(b, 3.42983, places=4)
        self.assertAlmostEqual(c, 12.57058, places=4)
        self.assertAlmostEqual(al, 90.03528, places=4)
        self.assertAlmostEqual(be, 89.93705, places=4)
        self.assertAlmostEqual(ga, 119.98783, places=4)

    def test_ub_and_scalars(self):
        self.assertAlmostEqual(self.par.ub[0, 0], 6.42657704760e-03, places=8)
        self.assertAlmostEqual(self.par.ub[0, 2], 3.25266817425e-02, places=8)
        self.assertAlmostEqual(self.par.wavelength, 0.4098, places=4)
        self.assertAlmostEqual(self.par.distance_mm, 159.941, places=3)
        self.assertAlmostEqual(self.par.beam_center[0], 1633.96272, places=3)
        self.assertAlmostEqual(self.par.beam_center[1], 1678.64114, places=3)
        self.assertAlmostEqual(self.par.pixel_size_mm, 0.075, places=4)
        self.assertAlmostEqual(self.par.alpha_deg, 50.0, places=4)

    def test_cell_from_ub_matches_parsed_cell(self):
        # UB is lambda-scaled, so the wavelength is required to recover the cell.
        derived = cell_from_ub(self.par.ub, self.par.wavelength)
        for got, want in zip(derived.as_tuple(), self.par.cell.as_tuple()):
            self.assertAlmostEqual(got, want, places=2)

    def test_b_matrix_reciprocal_lengths(self):
        B = b_matrix(self.par.cell)
        a_star = np.linalg.norm(B @ np.array([1.0, 0.0, 0.0]))
        c_star = np.linalg.norm(B @ np.array([0.0, 0.0, 1.0]))
        self.assertAlmostEqual(a_star, 0.3366, places=3)
        self.assertAlmostEqual(c_star, 0.0795, places=3)


class TestCrystal(unittest.TestCase):
    def test_cubic_b_matrix(self):
        B = b_matrix(UnitCell(10.0, 10.0, 10.0, 90.0, 90.0, 90.0))
        np.testing.assert_allclose(B, np.diag([0.1, 0.1, 0.1]), atol=1e-12)


if __name__ == "__main__":
    unittest.main()
