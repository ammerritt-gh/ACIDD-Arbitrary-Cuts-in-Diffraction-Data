"""Unit tests for the 2-D circular integrator (``arby_cut.integrate_area``).

Qt-free: a synthetic 2-D Gaussian blob on a numpy grid stands in for image data.
"""

import unittest

import numpy as np

from arby_cut.integrate_area import (
    AreaResult,
    disk_sum,
    expand_radius,
    shell_means,
)


def gaussian_image(width, height, cx, cy, amp=100.0, sigma=4.0, background=5.0):
    """A single 2-D Gaussian peak at sub-pixel ``(cx, cy)`` over a flat baseline."""
    yy, xx = np.mgrid[0:height, 0:width]
    r2 = (xx - cx) ** 2 + (yy - cy) ** 2
    return background + amp * np.exp(-0.5 * r2 / sigma ** 2)


class DiskSumTests(unittest.TestCase):
    def test_flat_field_sum_matches_pixel_count(self):
        data = np.full((50, 50), 3.0)
        raw, npix = disk_sum(data, 25.0, 25.0, 5.0)
        # Every counted pixel has value 3, so the sum is 3 * npix and npix ~ pi r^2.
        self.assertGreater(npix, 0)
        self.assertAlmostEqual(raw, 3.0 * npix)
        self.assertAlmostEqual(npix, np.pi * 25.0, delta=6.0)

    def test_non_finite_pixels_ignored(self):
        data = np.full((20, 20), 2.0)
        data[10, 10] = np.nan
        raw, npix = disk_sum(data, 10.0, 10.0, 3.0)
        self.assertTrue(np.isfinite(raw))
        # The NaN center pixel is excluded from both sum and count.
        self.assertAlmostEqual(raw, 2.0 * npix)

    def test_zero_radius_returns_empty(self):
        data = np.ones((10, 10))
        self.assertEqual(disk_sum(data, 5.0, 5.0, 0.0), (0.0, 0))

    def test_clips_to_bounds_near_edge(self):
        data = np.ones((10, 10))
        raw, npix = disk_sum(data, 0.0, 0.0, 3.0)
        # Roughly a quarter disk near the corner; still positive and finite.
        self.assertGreater(npix, 0)
        self.assertAlmostEqual(raw, float(npix))


class ShellMeansTests(unittest.TestCase):
    def test_decreases_outward_for_a_peak(self):
        data = gaussian_image(80, 80, 40.0, 40.0, amp=100.0, sigma=4.0, background=5.0)
        m = shell_means(data, 40.0, 40.0, 30)
        self.assertEqual(m.shape, (30,))
        # Inner shells brighter than the far tail.
        self.assertGreater(m[1], m[25])
        # Tail approaches the injected background.
        self.assertAlmostEqual(m[29], 5.0, delta=1.0)

    def test_length_and_nan_for_empty_shell(self):
        data = np.zeros((5, 5))
        m = shell_means(data, 2.0, 2.0, 10)
        self.assertEqual(m.shape, (10,))
        # Beyond the array everything is out of bounds -> nan.
        self.assertTrue(np.isnan(m[-1]))


class ExpandRadiusTests(unittest.TestCase):
    def test_recovers_net_volume_and_background(self):
        amp, sigma, bg = 100.0, 4.0, 5.0
        data = gaussian_image(120, 120, 60.0, 60.0, amp=amp, sigma=sigma, background=bg)
        res = expand_radius(data, 60.0, 60.0, r_max=40)
        self.assertIsInstance(res, AreaResult)
        # Background recovered close to injected level.
        self.assertAlmostEqual(res.background, bg, delta=1.0)
        # Radius captures the peak (a few sigma) without running to r_max.
        self.assertGreater(res.radius, 2 * sigma)
        self.assertLess(res.radius, 40)
        # Net integral of a 2-D Gaussian is 2*pi*amp*sigma^2; the disk out to the
        # stop radius captures most of it.
        analytic = 2.0 * np.pi * amp * sigma ** 2
        self.assertGreater(res.net, 0.75 * analytic)
        self.assertLess(res.net, 1.05 * analytic)
        # Raw sum exceeds net (background adds positive counts).
        self.assertGreater(res.raw, res.net)

    def test_survives_noise(self):
        rng = np.random.default_rng(0)
        amp, sigma, bg = 200.0, 5.0, 10.0
        data = gaussian_image(140, 140, 70.0, 70.0, amp=amp, sigma=sigma, background=bg)
        data = data + rng.normal(0.0, 2.0, size=data.shape)
        res = expand_radius(data, 70.0, 70.0, r_max=45)
        self.assertAlmostEqual(res.background, bg, delta=2.5)
        self.assertGreater(res.radius, 2 * sigma)
        analytic = 2.0 * np.pi * amp * sigma ** 2
        self.assertGreater(res.net, 0.7 * analytic)

    def test_flat_field_stops_early(self):
        # No peak: height ~ 0, so it should not grow to r_max chasing noise.
        data = np.full((60, 60), 7.0)
        res = expand_radius(data, 30.0, 30.0, r_max=25, min_radius=2)
        self.assertEqual(res.radius, 2)
        self.assertAlmostEqual(res.background, 7.0, delta=0.01)
        self.assertAlmostEqual(res.net, 0.0, delta=1e-6)


if __name__ == "__main__":
    unittest.main()
