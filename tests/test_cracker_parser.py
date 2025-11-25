"""
Unit tests for the cracker file parser and pixel converter.
"""

import unittest
import numpy as np
import os

from arby_cut.cracker_parser import parse_cracker_file, CrackerData, parse_img_header_angles
from arby_cut.models.pixel_converter import (
    DetectorGeometry, PixelConverter, create_converter_from_cracker
)


class TestCrackerParser(unittest.TestCase):
    """Test the cracker file parser."""

    def setUp(self):
        """Set up test fixtures."""
        self.data_dir = os.path.join(os.path.dirname(__file__), '..', 'data')
        self.cracker_file = os.path.join(self.data_dir, 'TaSe2_2_0002_0035_cracker.par')

    def test_parse_cracker_file_exists(self):
        """Test parsing an existing cracker file."""
        if not os.path.exists(self.cracker_file):
            self.skipTest("Cracker file not found")

        data = parse_cracker_file(self.cracker_file)

        # Check that key values are parsed
        self.assertIsInstance(data.ub_matrix, np.ndarray)
        self.assertEqual(data.ub_matrix.shape, (3, 3))
        self.assertAlmostEqual(data.wavelength, 0.4098, places=4)
        self.assertAlmostEqual(data.pixel_size_mm, 0.075, places=4)
        self.assertAlmostEqual(data.detector_distance_mm, 159.941, places=3)
        self.assertAlmostEqual(data.beam_center_x, 1633.96272, places=3)
        self.assertAlmostEqual(data.beam_center_y, 1678.64114, places=3)
        self.assertAlmostEqual(data.alpha_angle, 50.0, places=1)

    def test_parse_cracker_file_not_found(self):
        """Test that FileNotFoundError is raised for missing file."""
        with self.assertRaises(FileNotFoundError):
            parse_cracker_file('/nonexistent/path/file.par')

    def test_cracker_data_ub_matrix(self):
        """Test that the UB matrix is parsed correctly."""
        if not os.path.exists(self.cracker_file):
            self.skipTest("Cracker file not found")

        data = parse_cracker_file(self.cracker_file)

        # Check specific UB matrix values
        expected_ub = np.array([
            [6.42657704760e-03, 8.93240015668e-03, 3.25266817425e-02],
            [1.28800759555e-01, 1.06548481504e-01, -1.99400014902e-03],
            [-4.89829475323e-02, 8.71622446167e-02, -8.91877878825e-04],
        ])
        np.testing.assert_array_almost_equal(data.ub_matrix, expected_ub, decimal=10)

    def test_cracker_data_detector_rotations(self):
        """Test that detector rotation angles are parsed correctly."""
        if not os.path.exists(self.cracker_file):
            self.skipTest("Cracker file not found")

        data = parse_cracker_file(self.cracker_file)

        self.assertAlmostEqual(data.detector_rot_x1, -0.06569, places=5)
        self.assertAlmostEqual(data.detector_rot_x2, -0.05603, places=5)
        self.assertAlmostEqual(data.detector_rot_x3, 0.0, places=5)

    def test_parse_img_header_angles(self):
        """Test parsing angles from image header."""
        header = {
            'Omega start in deg': '29.5',
            'Omega end in deg': '30.0',
            'Theta start in deg': '0.0',
            'Kappa start in deg': '0.0',
            'Phi start in deg': '0.0',
        }

        angles = parse_img_header_angles(header)

        self.assertAlmostEqual(angles['omega_start'], 29.5)
        self.assertAlmostEqual(angles['omega_end'], 30.0)
        self.assertAlmostEqual(angles['theta'], 0.0)
        self.assertAlmostEqual(angles['kappa'], 0.0)
        self.assertAlmostEqual(angles['phi'], 0.0)

    def test_parse_img_header_angles_missing_keys(self):
        """Test parsing angles from header with missing keys."""
        header = {}

        angles = parse_img_header_angles(header)

        self.assertEqual(angles['omega_start'], 0.0)
        self.assertEqual(angles['omega_end'], 0.0)
        self.assertEqual(angles['theta'], 0.0)


class TestPixelConverter(unittest.TestCase):
    """Test the pixel converter with realistic geometry."""

    def setUp(self):
        """Set up test fixtures."""
        self.data_dir = os.path.join(os.path.dirname(__file__), '..', 'data')
        self.cracker_file = os.path.join(self.data_dir, 'TaSe2_2_0002_0035_cracker.par')

    def test_create_converter_from_cracker(self):
        """Test creating a converter from cracker data."""
        if not os.path.exists(self.cracker_file):
            self.skipTest("Cracker file not found")

        cracker_data = parse_cracker_file(self.cracker_file)
        converter = create_converter_from_cracker(cracker_data, omega_deg=29.75)

        self.assertIsInstance(converter, PixelConverter)
        self.assertEqual(converter.geometry.omega_deg, 29.75)
        self.assertEqual(converter.geometry.alpha_deg, 50.0)

    def test_pixel_to_hkl_beam_center_alpha_zero(self):
        """Test that beam center gives Q≈0 when alpha=0."""
        if not os.path.exists(self.cracker_file):
            self.skipTest("Cracker file not found")

        cracker_data = parse_cracker_file(self.cracker_file)

        # Create converter with alpha=0
        geometry = DetectorGeometry(
            pixel_size_mm=cracker_data.pixel_size_mm,
            x_beam_pixels=cracker_data.beam_center_x,
            y_beam_pixels=cracker_data.beam_center_y,
            detector_distance_mm=cracker_data.detector_distance_mm,
            wavelength_angstrom=cracker_data.wavelength,
            UB_matrix=cracker_data.ub_matrix,
            omega_deg=29.75,
            alpha_deg=0.0,  # No alpha
            detector_rot_x1=0.0,
            detector_rot_x2=0.0,
            detector_rot_x3=0.0,
        )
        converter = PixelConverter(geometry)

        beam_x = int(cracker_data.beam_center_x)
        beam_y = int(cracker_data.beam_center_y)

        q = converter.pixel_to_q(beam_x, beam_y)
        hkl = converter.pixel_to_hkl(beam_x, beam_y)

        # Q should be approximately zero at beam center with alpha=0
        self.assertLess(np.linalg.norm(q), 0.01)
        # HKL should be approximately (0, 0, 0)
        self.assertLess(abs(hkl[0]), 0.1)
        self.assertLess(abs(hkl[1]), 0.1)
        self.assertLess(abs(hkl[2]), 0.1)

    def test_pixel_to_hkl_beam_center_alpha_fifty(self):
        """Test that beam center gives non-zero Q when alpha=50."""
        if not os.path.exists(self.cracker_file):
            self.skipTest("Cracker file not found")

        cracker_data = parse_cracker_file(self.cracker_file)
        converter = create_converter_from_cracker(cracker_data, omega_deg=29.75)

        beam_x = int(cracker_data.beam_center_x)
        beam_y = int(cracker_data.beam_center_y)

        q = converter.pixel_to_q(beam_x, beam_y)
        hkl = converter.pixel_to_hkl(beam_x, beam_y)

        # Q should be non-zero at beam center with alpha=50
        self.assertGreater(np.linalg.norm(q), 1.0)
        # HKL values should be within physical range for this geometry
        self.assertGreater(abs(hkl[0]) + abs(hkl[1]) + abs(hkl[2]), 1.0)

    def test_grid_to_hkl(self):
        """Test vectorized HKL conversion for a grid."""
        if not os.path.exists(self.cracker_file):
            self.skipTest("Cracker file not found")

        cracker_data = parse_cracker_file(self.cracker_file)
        converter = create_converter_from_cracker(cracker_data, omega_deg=29.75)

        # Test with a small grid
        width, height = 10, 10
        hkl_grid = converter.grid_to_hkl(width, height)

        self.assertEqual(hkl_grid.shape, (height, width, 3))

        # Verify that single-pixel conversion matches grid conversion
        for i in range(0, width, 3):
            for j in range(0, height, 3):
                hkl_single = converter.pixel_to_hkl(i, j)
                np.testing.assert_array_almost_equal(
                    hkl_grid[j, i],
                    hkl_single,
                    decimal=6
                )

    def test_set_omega(self):
        """Test updating omega angle."""
        if not os.path.exists(self.cracker_file):
            self.skipTest("Cracker file not found")

        cracker_data = parse_cracker_file(self.cracker_file)
        converter = create_converter_from_cracker(cracker_data, omega_deg=0.0)

        hkl_omega0 = converter.pixel_to_hkl(1700, 1600)

        # Change omega
        converter.set_omega(30.0)
        hkl_omega30 = converter.pixel_to_hkl(1700, 1600)

        # HKL should change when omega changes
        self.assertFalse(np.allclose(hkl_omega0, hkl_omega30))


if __name__ == '__main__':
    unittest.main()
