"""Tests for AffinePlaneConverter (the unwarp reciprocal-layer pixel->HKL map)."""

import unittest

import numpy as np

from arby_cut.models.crystal import UnitCell
from arby_cut.models.pixel_converter import AffinePlaneConverter

CUBIC = UnitCell(10.0, 10.0, 10.0, 90.0, 90.0, 90.0)  # B = diag(0.1); a* = 0.1


def make_converter(scale=1000.0, Os=(0, 0, 0)):
    return AffinePlaneConverter.from_layer(
        type("L", (), {"name": "h_k_0", "Os": np.array(Os, float),
                       "L1": np.array([1.0, 0, 0]), "L2": np.array([0, 1.0, 0]), "res": 0.8})(),
        CUBIC,
        image_shape=(200, 200),
        scale=scale,
    )


class TestAffinePlaneConverter(unittest.TestCase):
    def test_center_maps_to_origin(self):
        conv = make_converter()
        cx, cy = conv.center
        self.assertEqual((cx, cy), (100.0, 100.0))
        np.testing.assert_allclose(conv.pixel_to_hkl(cx, cy), (0, 0, 0), atol=1e-12)

    def test_out_of_plane_origin_constant(self):
        conv = make_converter(Os=(0, 0, 1))
        np.testing.assert_allclose(conv.pixel_to_hkl(100, 100), (0, 0, 1), atol=1e-12)

    def test_pixel_offsets_to_integer_hkl(self):
        # 1000 px/(1/A) * a*=0.1 -> 100 px per Miller unit along each axis.
        conv = make_converter(scale=1000.0)
        np.testing.assert_allclose(conv.pixel_to_hkl(200, 100), (1, 0, 0), atol=1e-9)
        np.testing.assert_allclose(conv.pixel_to_hkl(100, 200), (0, 1, 0), atol=1e-9)
        np.testing.assert_allclose(conv.pixel_to_hkl(300, 300), (2, 2, 0), atol=1e-9)

    def test_default_scale_is_width_over_res(self):
        conv = make_converter(scale=None)
        self.assertAlmostEqual(conv.scale, 200 / 0.8)  # width / res

    def test_grid_to_hkl_shape(self):
        conv = make_converter()
        grid = conv.grid_to_hkl(5, 4)
        self.assertEqual(grid.shape, (4, 5, 3))
        np.testing.assert_allclose(grid[2, 1], conv.pixel_to_hkl(1, 2), atol=1e-12)

    def test_calibrate_scale_recovers_true_scale(self):
        true_scale = 1000.0
        # Integer-HKL peaks generated with the true scale (100 px per unit).
        peaks = np.array(
            [[200, 100], [100, 200], [300, 100], [100, 300], [200, 200]], dtype=float
        )
        conv = make_converter(scale=900.0)  # deliberately wrong
        refined = conv.calibrate_scale(peaks)
        self.assertAlmostEqual(refined, true_scale, places=3)


if __name__ == "__main__":
    unittest.main()
