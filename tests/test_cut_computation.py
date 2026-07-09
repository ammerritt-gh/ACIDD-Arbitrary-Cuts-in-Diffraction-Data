"""Unit tests for cut computation in ``acidd.view_model.ImgReaderViewModel``.

Qt-free: synthetic numpy images are patched in via ``get_data``.
"""

import unittest

import numpy as np

from acidd.view_model import ImgReaderViewModel


class CutComputationTests(unittest.TestCase):
    def test_cut_through_bright_spot(self):
        """A horizontal cut through a bright spot peaks well above baseline."""
        width, height = 100, 100
        test_data = np.ones((height, width), dtype=np.float32) * 10.0
        test_data[45:55, 45:55] = 100.0

        vm = ImgReaderViewModel()
        vm.image_size = (width, height)
        vm.get_data = lambda: test_data

        x1, y1 = 20.0, 50.0
        x2, y2 = 80.0, 50.0
        bin_size = 5.0
        step_size = 2.0

        bin_numbers, intensities = vm.compute_cut(
            x1, y1, x2, y2, bin_size, step_size
        )

        self.assertGreater(len(bin_numbers), 0)
        self.assertEqual(len(bin_numbers), len(intensities))
        self.assertGreaterEqual(intensities.min(), 0)

        # Baseline: same integration box over a uniform region at the edge.
        ux, uy = (x2 - x1), (y2 - y1)
        norm = np.hypot(ux, uy)
        ux, uy = ux / norm, uy / norm
        px, py = -uy, ux
        baseline = vm._integrate_box(
            test_data, test_data.shape[1], test_data.shape[0],
            10.0, 10.0,
            ux, uy, px, py,
            bin_size, step_size,
        )
        self.assertGreater(intensities.max(), baseline * 2)

    def test_point_in_polygon(self):
        vm = ImgReaderViewModel()
        square = [(0, 0), (1, 0), (1, 1), (0, 1)]

        self.assertTrue(vm._point_in_polygon(0.5, 0.5, square))
        self.assertFalse(vm._point_in_polygon(2.0, 2.0, square))

    def test_integrate_box_uniform_field(self):
        """Integrating a box over a uniform field returns area * value."""
        test_data = np.ones((50, 50), dtype=np.float32) * 5.0

        vm = ImgReaderViewModel()
        vm.get_data = lambda: test_data

        length, width_perp = 10.0, 10.0
        result = vm._integrate_box(
            test_data, 50, 50,
            25.0, 25.0,
            1.0, 0.0, 0.0, 1.0,
            length, width_perp,
        )

        expected = length * width_perp * 5.0
        # 20% tolerance for edge effects and sub-pixel sampling.
        self.assertLess(abs(result - expected), expected * 0.2)


if __name__ == "__main__":
    unittest.main()
