"""Unit tests for the reusable 2-D peak finder (``arby_cut.peak_find_2d``).

Qt-free: a synthetic 2-D Gaussian on a numpy grid plus a simple nearest-pixel
line sampler stand in for the app's image data and ``_sample_profile``.
"""

import unittest

import numpy as np

from arby_cut.peak_fit import peak_stands_out
from arby_cut.peak_find_2d import snap_to_local_max, find_peak_2d


def gaussian_image(width, height, cx, cy, amp=100.0, sigma=4.0, background=5.0):
    """A single 2-D Gaussian peak at sub-pixel ``(cx, cy)`` over a flat baseline."""
    yy, xx = np.mgrid[0:height, 0:width]
    r2 = (xx - cx) ** 2 + (yy - cy) ** 2
    return background + amp * np.exp(-0.5 * r2 / sigma ** 2)


def make_sampler(data):
    """A ``_sample_profile``-shaped bilinear line sampler over ``data``.

    Bilinear (not nearest-pixel) so the sampled profile is sub-pixel smooth, as
    the app's box integrator is — nearest-pixel quantization would keep the walk
    from settling to sub-pixel convergence.
    """
    h, w = data.shape

    def sample(x1, y1, x2, y2, bin_px, step):
        dx, dy = x2 - x1, y2 - y1
        line_len = float(np.hypot(dx, dy))
        if line_len < 1e-6:
            return None
        ux, uy = dx / line_len, dy / line_len
        n = max(int(np.ceil(line_len / step)), 1)
        t = (np.arange(n) + 0.5) * step
        xs = np.clip(x1 + t * ux, 0, w - 1.001)
        ys = np.clip(y1 + t * uy, 0, h - 1.001)
        x0 = np.floor(xs).astype(int)
        y0 = np.floor(ys).astype(int)
        fx = xs - x0
        fy = ys - y0
        val = (
            data[y0, x0] * (1 - fx) * (1 - fy)
            + data[y0, x0 + 1] * fx * (1 - fy)
            + data[y0 + 1, x0] * (1 - fx) * fy
            + data[y0 + 1, x0 + 1] * fx * fy
        )
        return t, val.astype(float), ux, uy, line_len

    return sample


class TestSnapToLocalMax(unittest.TestCase):
    def test_snaps_to_brightest_pixel(self):
        data = gaussian_image(100, 100, 63.4, 37.2)
        # Near-click a few pixels off the apex; snap should land on the peak pixel.
        x, y = snap_to_local_max(data, 66, 39, radius=5)
        self.assertEqual((x, y), (63.0, 37.0))

    def test_returns_input_when_no_radius(self):
        data = gaussian_image(20, 20, 10.0, 10.0)
        self.assertEqual(snap_to_local_max(data, 3, 4, radius=0), (3.0, 4.0))

    def test_clamps_window_at_edges(self):
        data = gaussian_image(30, 30, 1.0, 1.0)
        x, y = snap_to_local_max(data, 0, 0, radius=5)
        self.assertEqual((x, y), (1.0, 1.0))

    def test_ignores_non_finite(self):
        data = gaussian_image(30, 30, 15.0, 15.0)
        data[15, 15] = np.nan  # apex is NaN; snap must skip it
        x, y = snap_to_local_max(data, 15, 15, radius=3)
        self.assertTrue(np.isfinite(data[int(y), int(x)]))


class TestFindPeak2D(unittest.TestCase):
    def _run(self, data, x0, y0, **kw):
        return find_peak_2d(
            x0, y0, make_sampler(data),
            half_len=25.0, bin_px=5.0, fit_step=0.5,
            bounds=(data.shape[1], data.shape[0]), **kw,
        )

    def test_converges_to_subpixel_center(self):
        cx, cy = 63.4, 37.2
        data = gaussian_image(120, 100, cx, cy)
        result = self._run(data, 60, 40)  # start a few pixels off
        self.assertIsNotNone(result)
        self.assertTrue(result.converged)
        self.assertLessEqual(result.iterations, 6)
        self.assertAlmostEqual(result.x, cx, delta=1.0)
        self.assertAlmostEqual(result.y, cy, delta=1.0)

    def test_flat_region_returns_none(self):
        data = np.full((80, 80), 12.0)
        self.assertIsNone(self._run(data, 40, 40))

    def test_pure_noise_returns_none(self):
        rng = np.random.default_rng(0)
        data = 10.0 + rng.normal(0.0, 0.5, size=(80, 80))
        self.assertIsNone(self._run(data, 40, 40))


class TestPeakStandsOut(unittest.TestCase):
    def test_clear_peak_accepted(self):
        y = np.array([1.0, 1.0, 1.0, 50.0, 1.0, 1.0, 1.0])
        self.assertTrue(peak_stands_out(y, height=49.0))

    def test_flat_profile_rejected(self):
        y = np.full(10, 5.0)
        self.assertFalse(peak_stands_out(y, height=0.0))

    def test_below_noise_rejected(self):
        rng = np.random.default_rng(1)
        y = 10.0 + rng.normal(0.0, 1.0, size=200)
        self.assertFalse(peak_stands_out(y, height=1.0))


if __name__ == "__main__":
    unittest.main()
