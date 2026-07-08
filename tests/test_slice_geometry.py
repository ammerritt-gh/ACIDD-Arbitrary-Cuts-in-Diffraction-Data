"""Tests for the derived slice geometry: HKL pixel sizes, inverse map, axis
labels, longitudinal/transverse directions, and crystal-system classification."""

import os
import unittest

import numpy as np

from arby_cut.models.crystal import UnitCell, classify_crystal_system
from arby_cut.models.pixel_converter import AffinePlaneConverter
from arby_cut.view_model import ImgReaderViewModel

SAMPLE_IMG = os.path.join(
    os.path.dirname(os.path.dirname(__file__)),
    "data", "TaSe2_1_5K", "scan0004", "unwarp", "TaSe2_1_5K_0004_unwarp_hk3.img",
)

CUBIC = UnitCell(10.0, 10.0, 10.0, 90.0, 90.0, 90.0)  # B = diag(0.1); a* = 0.1
# Refined pseudo-hexagonal cell (angles slightly off 90/120), like real TaSe2.
HEX = UnitCell(3.430, 3.430, 12.571, 90.03, 89.94, 119.99)


def make_converter(cell=CUBIC, scale=1000.0, Os=(0, 0, 0), L1=(1, 0, 0), L2=(0, 1, 0)):
    layer = type(
        "L", (),
        {"name": "layer", "Os": np.array(Os, float), "L1": np.array(L1, float),
         "L2": np.array(L2, float), "res": 0.8, "lauecode": 0},
    )()
    return AffinePlaneConverter.from_layer(layer, cell, image_shape=(200, 200), scale=scale)


class TestPixelSizeHKL(unittest.TestCase):
    def test_pixel_step_matches_finite_difference(self):
        conv = make_converter(cell=HEX, scale=1500.0)
        cx, cy = conv.center
        dhkl_x, dhkl_y, inv_a = conv.pixel_step_hkl()
        fd_x = np.array(conv.pixel_to_hkl(cx + 1, cy)) - np.array(conv.pixel_to_hkl(cx, cy))
        fd_y = np.array(conv.pixel_to_hkl(cx, cy + 1)) - np.array(conv.pixel_to_hkl(cx, cy))
        np.testing.assert_allclose(dhkl_x, fd_x, atol=1e-12)
        np.testing.assert_allclose(dhkl_y, fd_y, atol=1e-12)
        self.assertAlmostEqual(inv_a, 1.0 / conv.scale)

    def test_cubic_pixel_size_isotropic_in_rlu(self):
        conv = make_converter(cell=CUBIC, scale=1000.0)
        dhkl_x, dhkl_y, _ = conv.pixel_step_hkl()
        # Cubic: image axes map to pure H and pure K with equal r.l.u. steps.
        self.assertAlmostEqual(dhkl_x[0], dhkl_y[1])
        np.testing.assert_allclose(dhkl_x[1:], 0.0, atol=1e-12)

    def test_hexagonal_y_axis_is_not_pure_k(self):
        # gamma ~ 120 deg means image-Y (orthonormalized) mixes -H into K.
        conv = make_converter(cell=HEX, L1=(1, 0, 0), L2=(0, 1, 0))
        _, dhkl_y, _ = conv.pixel_step_hkl()
        self.assertGreater(abs(dhkl_y[0]), 1e-6)  # non-zero H component


class TestInverseMap(unittest.TestCase):
    def test_round_trip(self):
        conv = make_converter(cell=HEX, scale=1500.0)
        for (x, y) in [conv.center, (10.0, 190.0), (175.0, 33.0)]:
            hkl = conv.pixel_to_hkl(x, y)
            xb, yb, oop = conv.hkl_to_pixel(hkl)
            self.assertAlmostEqual(xb, x, places=6)
            self.assertAlmostEqual(yb, y, places=6)
            self.assertLess(oop, 1e-9)  # in-plane point has ~0 residual

    def test_out_of_plane_residual_flagged(self):
        conv = make_converter(cell=CUBIC, scale=1000.0, Os=(0, 0, 0))
        # (0, 0, 1) is out of the h-k-0 plane by |B @ (0,0,1)| = 0.1 (1/A).
        _, _, oop = conv.hkl_to_pixel((0.0, 0.0, 1.0))
        self.assertAlmostEqual(oop, 0.1, places=6)


class TestAxisLabels(unittest.TestCase):
    def test_fixed_index_and_labels(self):
        conv = make_converter(cell=CUBIC, Os=(0, 0, 3))
        labels = conv.axis_hkl_labels()
        self.assertEqual(labels["x"], "H")
        self.assertEqual(labels["y"], "K")
        self.assertEqual(conv.fixed_index(), 2)
        self.assertIn("L = 3.000", labels["fixed"])

    def test_rlu_per_pixel_axis_aligned(self):
        conv = make_converter(cell=CUBIC, scale=1000.0)
        dhkl_x, _, _ = conv.pixel_step_hkl()
        # Along image-X the r.l.u. distance per pixel is exactly the H-step.
        self.assertAlmostEqual(conv.rlu_per_pixel_along(1.0, 0.0), abs(dhkl_x[0]))


class TestRadialTransverse(unittest.TestCase):
    def test_perpendicular_and_in_plane_origin(self):
        conv = make_converter(cell=CUBIC, scale=1000.0, Os=(0, 0, 0))
        # Point off-center in an origin-containing slice -> radial fully in-plane.
        L, T, tilt = conv.radial_transverse(200.0, 100.0)  # HKL (1, 0, 0)
        self.assertAlmostEqual(float(L @ T), 0.0, places=12)
        self.assertAlmostEqual(tilt, 0.0, places=6)

    def test_off_origin_slice_has_large_tilt(self):
        conv = make_converter(cell=CUBIC, scale=1000.0, Os=(0, 0, 1))
        # Slice centre sits at (0,0,1); radial to the origin is fully out-of-plane.
        _, _, tilt = conv.radial_transverse(*conv.center)
        self.assertAlmostEqual(tilt, 90.0, places=3)


class TestInplaneAxisDirs(unittest.TestCase):
    def test_cubic_axes_are_orthogonal_and_axis_aligned(self):
        # Cubic h-k-0 layer: U along image-X (a*), V along image-Y (b*), 90 deg apart.
        conv = make_converter(cell=CUBIC, scale=1000.0, Os=(0, 0, 3))
        u_dir, v_dir, u_index, v_index = conv.inplane_axis_dirs()
        self.assertEqual((u_index, v_index), (0, 1))  # free indices H, K
        self.assertAlmostEqual(float(u_dir @ v_dir), 0.0, places=6)
        np.testing.assert_allclose(np.abs(u_dir), [1.0, 0.0], atol=1e-6)
        np.testing.assert_allclose(np.abs(v_dir), [0.0, 1.0], atol=1e-6)

    def test_hexagonal_axes_are_non_perpendicular(self):
        # gamma ~ 120 deg: the two crystal axes are ~60/120 deg apart on screen.
        conv = make_converter(cell=HEX, L1=(1, 0, 0), L2=(0, 1, 0))
        u_dir, v_dir, _, _ = conv.inplane_axis_dirs()
        cos = abs(float(u_dir @ v_dir))
        self.assertGreater(cos, 0.4)   # clearly not perpendicular
        self.assertLess(cos, 0.6)      # ~ cos(60 deg) = 0.5

    def test_u_dir_follows_a_star_row(self):
        # Stepping one r.l.u. in H must move purely along u_dir.
        conv = make_converter(cell=HEX, scale=1500.0, Os=(0, 0, 0))
        u_dir, _, _, _ = conv.inplane_axis_dirs()
        p0 = np.array(conv.hkl_to_pixel((0.0, 0.0, 0.0))[:2])
        p1 = np.array(conv.hkl_to_pixel((1.0, 0.0, 0.0))[:2])
        step = p1 - p0
        step /= np.hypot(*step)
        np.testing.assert_allclose(step, u_dir, atol=1e-9)

    def test_none_when_no_fixed_index(self):
        # An oblique layer: image-Y mixes K and L, so no single Miller index is
        # held constant across the slice -> U/V is undefined.
        conv = make_converter(cell=CUBIC, L1=(1, 0, 0), L2=(0, 1, 1))
        self.assertIsNone(conv.fixed_index())
        self.assertIsNone(conv.inplane_axis_dirs())


class TestObliqueBinCenters(unittest.TestCase):
    def test_perp_dir_override_sets_box_width_axis(self):
        # A horizontal cut with an oblique width direction keeps its along-line
        # unit vector but adopts the supplied (normalized) perp direction.
        perp = (1.0, 1.0)  # 45 deg, deliberately not perpendicular to the line
        ux, uy, px, py, nums, centers = ImgReaderViewModel._cut_bin_centers(
            0.0, 0.0, 100.0, 0.0, 10.0, perp
        )
        self.assertAlmostEqual(ux, 1.0)
        self.assertAlmostEqual(uy, 0.0)
        inv_sqrt2 = 1.0 / np.sqrt(2.0)
        self.assertAlmostEqual(px, inv_sqrt2)
        self.assertAlmostEqual(py, inv_sqrt2)

    def test_default_perp_is_pixel_perpendicular(self):
        ux, uy, px, py, _, _ = ImgReaderViewModel._cut_bin_centers(
            0.0, 0.0, 100.0, 0.0, 10.0
        )
        self.assertAlmostEqual(px, 0.0)
        self.assertAlmostEqual(py, 1.0)


class TestCrystalSystem(unittest.TestCase):
    def test_cubic(self):
        self.assertEqual(classify_crystal_system(CUBIC), "cubic")

    def test_hexagonal_with_refined_angles(self):
        self.assertEqual(classify_crystal_system(HEX), "hexagonal")

    def test_tetragonal(self):
        self.assertEqual(
            classify_crystal_system(UnitCell(4.0, 4.0, 6.0, 90.0, 90.0, 90.0)),
            "tetragonal",
        )

    def test_orthorhombic(self):
        self.assertEqual(
            classify_crystal_system(UnitCell(4.0, 5.0, 6.0, 90.0, 90.0, 90.0)),
            "orthorhombic",
        )

    def test_monoclinic(self):
        self.assertEqual(
            classify_crystal_system(UnitCell(4.0, 5.0, 6.0, 90.0, 105.0, 90.0)),
            "monoclinic",
        )

    def test_triclinic(self):
        self.assertEqual(
            classify_crystal_system(UnitCell(4.0, 5.0, 6.0, 80.0, 105.0, 95.0)),
            "triclinic",
        )


class TestCutAxisFormatting(unittest.TestCase):
    def test_bin_centers_align_with_endpoints(self):
        ux, uy, px, py, nums, centers = ImgReaderViewModel._cut_bin_centers(
            0.0, 0.0, 100.0, 0.0, 10.0
        )
        self.assertEqual(len(nums), len(centers))
        self.assertAlmostEqual(centers[0][0], 5.0)  # first bin center at t=0.5*step
        self.assertAlmostEqual(uy, 0.0)

    def test_fmt_num_kills_noise_and_keeps_honest_decimals(self):
        self.assertEqual(ImgReaderViewModel._fmt_num(-2.377e-20), "0")
        self.assertEqual(ImgReaderViewModel._fmt_num(2.017), "2.017")  # not snapped to 2
        self.assertEqual(ImgReaderViewModel._fmt_num(1.0), "1")

    def test_direction_tuple(self):
        vm = ImgReaderViewModel()
        # single varying axis L; H fixed at 2.017, K noise -> 0
        self.assertEqual(vm._direction_tuple([2], np.array([2.017, -1e-21, 0.5])), "(2.017, 0, L)")
        # two varying axes H and L; K fixed 0
        self.assertEqual(vm._direction_tuple([0, 2], np.array([2.017, 0.0, 0.5])), "(H, 0, L)")

    def test_parametric_tuple_factors_axes(self):
        vm = ImgReaderViewModel()
        # square (1,0,1)->(2,0,0): equal rates
        self.assertEqual(
            vm._parametric_tuple(np.array([1., 0, 1]), np.array([1., 0, -1]), [0, 2], 0),
            "(1+x, 0, 1-x)",
        )
        # L changes twice as fast as H -> coefficient 2 on L (user's example)
        self.assertEqual(
            vm._parametric_tuple(np.array([1., 0, 1]), np.array([1., 0, -2]), [0, 2], 0),
            "(1+x, 0, 1-2x)",
        )


@unittest.skipUnless(os.path.exists(SAMPLE_IMG), f"missing sample image: {SAMPLE_IMG}")
class TestCutAxisOnSample(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.vm = ImgReaderViewModel()
        cls.vm.load_file(SAMPLE_IMG)

    def test_axis_aligned_cut_is_single_index(self):
        # Along image-X the hk3 layer varies only H (K, L fixed).
        ax = self.vm.format_cut_axis(1400, 1632, 2000, 1632, 20.0)
        self.assertIsNotNone(ax)
        self.assertEqual(ax["label"], "H (r.l.u.)")
        self.assertTrue(ax["title"].startswith("(H,"))
        self.assertTrue(ax["title"].rstrip(")").endswith("3"))  # L fixed at 3

    def test_diagonal_cut_factors_axes(self):
        # A diagonal on the hk3 layer varies H and K; L stays 3.
        ax = self.vm.format_cut_axis(1400, 1400, 2000, 2000, 20.0)
        self.assertIsNotNone(ax)
        self.assertTrue(ax["label"].startswith("("))  # parametric tuple label
        self.assertIn("x", ax["label"])
        self.assertEqual(ax["title"], "(H, K, 3)")


if __name__ == "__main__":
    unittest.main()
