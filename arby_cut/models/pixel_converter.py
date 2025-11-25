"""Utilities for converting detector pixel positions into HKL coordinates."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional, Tuple, TYPE_CHECKING

import numpy as np

if TYPE_CHECKING:
    from arby_cut.cracker_parser import CrackerData

__all__ = [
    "DetectorGeometry",
    "PixelConverter",
    "PixelConverterError",
    "get_default_converter",
    "set_default_converter",
    "reset_default_converter",
    "create_converter_from_cracker",
]


def _rotation_x(angle_rad: float) -> np.ndarray:
    """Rotation matrix about the x-axis."""
    c, s = np.cos(angle_rad), np.sin(angle_rad)
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]], dtype=np.float64)


def _rotation_y(angle_rad: float) -> np.ndarray:
    """Rotation matrix about the y-axis."""
    c, s = np.cos(angle_rad), np.sin(angle_rad)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]], dtype=np.float64)


def _rotation_z(angle_rad: float) -> np.ndarray:
    """Rotation matrix about the z-axis."""
    c, s = np.cos(angle_rad), np.sin(angle_rad)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]], dtype=np.float64)


@dataclass
class DetectorGeometry:
    """Container for detector and beamline parameters.

    This dataclass holds all the geometric parameters needed to convert
    pixel coordinates to reciprocal space (HKL) coordinates.
    """

    pixel_size_mm: float
    x_beam_pixels: float
    y_beam_pixels: float
    detector_distance_mm: float
    wavelength_angstrom: float
    UB_matrix: np.ndarray

    # Goniometer angle (omega) at the time of measurement
    omega_deg: float = 0.0

    # Detector arm alpha angle (typically 50 degrees for this geometry)
    alpha_deg: float = 50.0

    # Detector orientation tilts (degrees)
    detector_rot_x1: float = 0.0  # d1
    detector_rot_x2: float = 0.0  # d2
    detector_rot_x3: float = 0.0  # d3

    # Beam orientation corrections (degrees)
    beam_rot_x2: float = 0.0  # b2
    beam_rot_x3: float = 0.0  # b3

    # Zero corrections for goniometer angles (degrees)
    omega_zero: float = 0.0
    theta_zero: float = 0.0
    kappa_zero: float = 0.0
    phi_zero: float = 0.0


class PixelConverterError(RuntimeError):
    """Raised when a pixel cannot be converted into a reciprocal-space vector."""


class PixelConverter:
    """Convert detector pixel coordinates into scattering vectors and HKL.

    This converter implements the full geometric transformation accounting for:
    - Detector position and orientation
    - Sample rotation (omega angle)
    - Detector arm angle (alpha)
    - Detector tilts (d1, d2, d3)
    - Beam orientation corrections
    """

    def __init__(self, geometry: DetectorGeometry) -> None:
        self.geometry = geometry
        self._ub_inv = np.linalg.inv(geometry.UB_matrix)
        self._compute_rotation_matrices()

    def _compute_rotation_matrices(self) -> None:
        """Pre-compute the rotation matrices for efficiency."""
        g = self.geometry

        # Corrected omega angle (apply zero correction)
        omega_corrected = g.omega_deg + g.omega_zero

        # Omega rotation: sample rotation around the vertical axis
        # In the lab frame, omega rotates around Z (vertical)
        self._omega_matrix = _rotation_z(np.radians(omega_corrected))

        # Detector tilts: small corrections to detector orientation
        d1_rad = np.radians(g.detector_rot_x1)
        d2_rad = np.radians(g.detector_rot_x2)
        d3_rad = np.radians(g.detector_rot_x3)

        # Combined detector tilt: R = Rz(d3) @ Ry(d2) @ Rx(d1)
        self._detector_tilt = _rotation_z(d3_rad) @ _rotation_y(d2_rad) @ _rotation_x(d1_rad)

        # Alpha angle: detector arm position
        # Alpha rotates the detector arm around the horizontal axis
        self._alpha_matrix = _rotation_x(np.radians(g.alpha_deg))

    def set_omega(self, omega_deg: float) -> None:
        """Update the omega angle and recompute rotation matrices."""
        self.geometry = DetectorGeometry(
            pixel_size_mm=self.geometry.pixel_size_mm,
            x_beam_pixels=self.geometry.x_beam_pixels,
            y_beam_pixels=self.geometry.y_beam_pixels,
            detector_distance_mm=self.geometry.detector_distance_mm,
            wavelength_angstrom=self.geometry.wavelength_angstrom,
            UB_matrix=self.geometry.UB_matrix,
            omega_deg=omega_deg,
            alpha_deg=self.geometry.alpha_deg,
            detector_rot_x1=self.geometry.detector_rot_x1,
            detector_rot_x2=self.geometry.detector_rot_x2,
            detector_rot_x3=self.geometry.detector_rot_x3,
            beam_rot_x2=self.geometry.beam_rot_x2,
            beam_rot_x3=self.geometry.beam_rot_x3,
            omega_zero=self.geometry.omega_zero,
            theta_zero=self.geometry.theta_zero,
            kappa_zero=self.geometry.kappa_zero,
            phi_zero=self.geometry.phi_zero,
        )
        self._compute_rotation_matrices()

    def _pixel_to_lab_direction(self, i: float, j: float) -> np.ndarray:
        """Convert pixel coordinates to a direction vector in the lab frame.

        The detector coordinate system has:
        - x along the detector horizontal
        - y along the detector vertical
        - z perpendicular to the detector face (toward sample)

        This is then transformed by the detector tilts and alpha angle.
        """
        g = self.geometry

        # Pixel position relative to beam center in mm
        x_det = (i - g.x_beam_pixels) * g.pixel_size_mm
        y_det = (j - g.y_beam_pixels) * g.pixel_size_mm
        z_det = g.detector_distance_mm

        # Direction in detector frame (pointing from sample to pixel)
        det_vec = np.array([x_det, y_det, z_det], dtype=np.float64)

        # Apply detector tilts (small corrections)
        tilted_vec = self._detector_tilt @ det_vec

        # Apply alpha angle (detector arm rotation)
        # The alpha angle tilts the detector arm in the vertical scattering plane
        lab_vec = self._alpha_matrix @ tilted_vec

        return lab_vec

    def pixel_to_q_lab(self, i: float, j: float) -> np.ndarray:
        """Return the scattering vector Q in the lab frame.

        The lab frame is fixed with:
        - Z along the incident beam direction
        - Y vertical (up)
        - X horizontal (to the right when facing downstream)
        """
        direction = self._pixel_to_lab_direction(i, j)
        norm = np.linalg.norm(direction)
        if norm == 0.0:
            raise PixelConverterError("Detector direction vector has zero length.")

        wavelength = self.geometry.wavelength_angstrom

        # k_f: wave vector of the scattered beam (in lab frame)
        # Points from sample toward the detector pixel
        k_f = direction / (wavelength * norm)

        # k_i: wave vector of the incident beam
        # Pointing along +Z in the lab frame
        k_i = np.array([0.0, 0.0, 1.0 / wavelength], dtype=np.float64)

        # Q = k_f - k_i in lab frame
        return k_f - k_i

    def pixel_to_q(self, i: float, j: float) -> np.ndarray:
        """Return the scattering vector Q in the crystal frame.

        This applies the inverse omega rotation to transform from lab to crystal frame.
        """
        q_lab = self.pixel_to_q_lab(i, j)

        # Transform from lab frame to crystal frame using inverse omega rotation
        # Q_crystal = R_omega^(-1) @ Q_lab = R_omega.T @ Q_lab
        omega_inv = self._omega_matrix.T
        return omega_inv @ q_lab

    def pixel_to_hkl(self, i: float, j: float) -> Tuple[float, float, float]:
        """Return the (H, K, L) coordinates for a detector pixel."""
        q_vec = self.pixel_to_q(i, j)
        hkl = self._ub_inv @ q_vec
        return float(hkl[0]), float(hkl[1]), float(hkl[2])

    def grid_to_hkl(self, width: int, height: int) -> np.ndarray:
        """Vectorized conversion for an entire detector plane."""
        g = self.geometry

        # Create pixel coordinate grids
        i_coords = np.arange(width, dtype=np.float64)
        j_coords = np.arange(height, dtype=np.float64)
        i_grid, j_grid = np.meshgrid(i_coords, j_coords)

        # Pixel positions in mm relative to beam center
        x_det = (i_grid - g.x_beam_pixels) * g.pixel_size_mm
        y_det = (j_grid - g.y_beam_pixels) * g.pixel_size_mm
        z_det = np.full_like(x_det, g.detector_distance_mm)

        # Stack into direction vectors
        det_vecs = np.stack([x_det, y_det, z_det], axis=-1)

        # Apply detector tilts
        tilted_vecs = np.einsum('ij,...j->...i', self._detector_tilt, det_vecs)

        # Apply alpha angle
        lab_vecs = np.einsum('ij,...j->...i', self._alpha_matrix, tilted_vecs)

        # Normalize
        norms = np.linalg.norm(lab_vecs, axis=-1, keepdims=True)
        if np.any(norms == 0):
            raise PixelConverterError("Encountered zero-length direction vector when converting grid.")

        wavelength = g.wavelength_angstrom

        # k_f in lab frame
        k_f = lab_vecs / (wavelength * norms)

        # k_i in lab frame
        k_i = np.array([0.0, 0.0, 1.0 / wavelength], dtype=np.float64)

        # Q in lab frame
        q_lab = k_f - k_i

        # Transform to crystal frame
        omega_inv = self._omega_matrix.T
        q_crystal = np.einsum('ij,...j->...i', omega_inv, q_lab)

        # Convert to HKL
        hkl = np.einsum('ij,...j->...i', self._ub_inv, q_crystal)

        return hkl


_DEFAULT_CONVERTER: PixelConverter | None = None


def get_default_converter() -> PixelConverter | None:
    """Return the default converter if one has been set, otherwise None."""
    return _DEFAULT_CONVERTER


def set_default_converter(converter: PixelConverter) -> None:
    """Set the default converter to be used by ImgReader."""
    global _DEFAULT_CONVERTER
    _DEFAULT_CONVERTER = converter


def reset_default_converter() -> None:
    """Reset the default converter to None."""
    global _DEFAULT_CONVERTER
    _DEFAULT_CONVERTER = None


def create_converter_from_cracker(
    cracker_data: "CrackerData",
    omega_deg: float = 0.0,
) -> PixelConverter:
    """Create a PixelConverter from parsed cracker file data.

    Args:
        cracker_data: Parsed cracker file data.
        omega_deg: Omega angle from the image header.

    Returns:
        Configured PixelConverter.
    """
    geometry = DetectorGeometry(
        pixel_size_mm=cracker_data.pixel_size_mm,
        x_beam_pixels=cracker_data.beam_center_x,
        y_beam_pixels=cracker_data.beam_center_y,
        detector_distance_mm=cracker_data.detector_distance_mm,
        wavelength_angstrom=cracker_data.wavelength,
        UB_matrix=cracker_data.ub_matrix,
        omega_deg=omega_deg,
        alpha_deg=cracker_data.alpha_angle,
        detector_rot_x1=cracker_data.detector_rot_x1,
        detector_rot_x2=cracker_data.detector_rot_x2,
        detector_rot_x3=cracker_data.detector_rot_x3,
        beam_rot_x2=cracker_data.beam_rot_x2,
        beam_rot_x3=cracker_data.beam_rot_x3,
        omega_zero=cracker_data.omega_zero,
        theta_zero=cracker_data.theta_zero,
        kappa_zero=cracker_data.kappa_zero,
        phi_zero=cracker_data.phi_zero,
    )
    return PixelConverter(geometry)


def _demo() -> None:
    from arby_cut.cracker_parser import parse_cracker_file
    import os

    # Load cracker file
    data_dir = os.path.join(os.path.dirname(__file__), '..', '..', 'data')
    cracker_path = os.path.join(data_dir, 'TaSe2_2_0002_0035_cracker.par')

    if os.path.exists(cracker_path):
        cracker_data = parse_cracker_file(cracker_path)
        # Use omega from the header example (midpoint of omega range)
        omega_deg = (29.5 + 30.0) / 2.0  # 29.75 degrees
        converter = create_converter_from_cracker(cracker_data, omega_deg)
    else:
        # Fallback to hardcoded values
        geometry = DetectorGeometry(
            pixel_size_mm=0.075,
            x_beam_pixels=1633.96272,
            y_beam_pixels=1678.64114,
            detector_distance_mm=159.941,
            wavelength_angstrom=0.4098,
            UB_matrix=np.array(
                [
                    [6.42657704760e-03, 8.93240015668e-03, 3.25266817425e-02],
                    [1.28800759555e-01, 1.06548481504e-01, -1.99400014902e-03],
                    [-4.89829475323e-02, 8.71622446167e-02, -8.91877878825e-04],
                ],
                dtype=np.float64,
            ),
            omega_deg=29.75,
            alpha_deg=50.0,
        )
        converter = PixelConverter(geometry)

    # Test some pixels
    test_pixels = [
        (1634, 1678),  # Beam center
        (1700, 1600),
        (1500, 1500),
        (2000, 2000),
    ]

    print("Testing HKL conversion:")
    for i, j in test_pixels:
        hkl = converter.pixel_to_hkl(i, j)
        print(f"  Pixel ({i}, {j}) -> HKL: ({hkl[0]:.4f}, {hkl[1]:.4f}, {hkl[2]:.4f})")


if __name__ == "__main__":
    _demo()
