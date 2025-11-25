"""Parser for CrysAlis cracker parameter files (.par format).

This module parses the CrysAlis parameter files to extract crystallographic
and instrument configuration data needed for HKL calculations.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import numpy as np


@dataclass
class CrackerData:
    """Container for parsed cracker file data."""

    # UB matrix (3x3)
    ub_matrix: np.ndarray = field(default_factory=lambda: np.eye(3))

    # Wavelength in Angstroms
    wavelength: float = 0.4098

    # Detector geometry
    pixel_size_mm: float = 0.075
    detector_distance_mm: float = 159.941
    beam_center_x: float = 1634.0
    beam_center_y: float = 1678.0

    # Detector orientation angles (degrees)
    detector_rot_x1: float = 0.0  # d1 rotation about x1 axis
    detector_rot_x2: float = 0.0  # d2 rotation about x2 axis
    detector_rot_x3: float = 0.0  # d3 rotation about x3 axis

    # Beam orientation angles (degrees)
    beam_rot_x2: float = 0.0  # b2 rotation
    beam_rot_x3: float = 0.0  # b3 rotation

    # Goniometer alpha/beta angles (degrees)
    alpha_angle: float = 50.0
    beta_angle: float = 0.0

    # Goniometer zero corrections (degrees)
    omega_zero: float = 0.0
    theta_zero: float = 0.0
    kappa_zero: float = 0.0
    phi_zero: float = 0.0

    def get_detector_rotation_matrix(self) -> np.ndarray:
        """Calculate the detector rotation matrix from d1, d2, d3 angles."""
        # Convert to radians
        d1 = np.radians(self.detector_rot_x1)
        d2 = np.radians(self.detector_rot_x2)
        d3 = np.radians(self.detector_rot_x3)

        # Rotation matrices for each axis
        # R_x1 (rotation about x1)
        rx1 = np.array([
            [1, 0, 0],
            [0, np.cos(d1), -np.sin(d1)],
            [0, np.sin(d1), np.cos(d1)]
        ])

        # R_x2 (rotation about x2)
        rx2 = np.array([
            [np.cos(d2), 0, np.sin(d2)],
            [0, 1, 0],
            [-np.sin(d2), 0, np.cos(d2)]
        ])

        # R_x3 (rotation about x3)
        rx3 = np.array([
            [np.cos(d3), -np.sin(d3), 0],
            [np.sin(d3), np.cos(d3), 0],
            [0, 0, 1]
        ])

        # Combined rotation: R = R_x3 @ R_x2 @ R_x1
        return rx3 @ rx2 @ rx1


def parse_cracker_file(filepath: str | Path) -> CrackerData:
    """Parse a CrysAlis cracker parameter file.

    Args:
        filepath: Path to the .par or .txt cracker file.

    Returns:
        CrackerData object with parsed parameters.

    Raises:
        FileNotFoundError: If the file doesn't exist.
        ValueError: If the file format is not recognized.
    """
    filepath = Path(filepath)
    if not filepath.exists():
        raise FileNotFoundError(f"Cracker file not found: {filepath}")

    # Read the file content, handling potential binary characters
    try:
        content = filepath.read_text(encoding='utf-8', errors='replace')
    except Exception:
        # Try reading as binary and decode
        raw_bytes = filepath.read_bytes()
        content = raw_bytes.decode('latin-1', errors='replace')

    data = CrackerData()

    # Parse CRYSTALLOGRAPHY UB matrix
    # Format: CRYSTALLOGRAPHY UB ub11 ub12 ub13 ub21 ub22 ub23 ub31 ub32 ub33
    ub_match = re.search(
        r'CRYSTALLOGRAPHY\s+UB\s+'
        r'([+-]?\d+\.?\d*[Ee]?[+-]?\d*)\s+'
        r'([+-]?\d+\.?\d*[Ee]?[+-]?\d*)\s+'
        r'([+-]?\d+\.?\d*[Ee]?[+-]?\d*)\s+'
        r'([+-]?\d+\.?\d*[Ee]?[+-]?\d*)\s+'
        r'([+-]?\d+\.?\d*[Ee]?[+-]?\d*)\s+'
        r'([+-]?\d+\.?\d*[Ee]?[+-]?\d*)\s+'
        r'([+-]?\d+\.?\d*[Ee]?[+-]?\d*)\s+'
        r'([+-]?\d+\.?\d*[Ee]?[+-]?\d*)\s+'
        r'([+-]?\d+\.?\d*[Ee]?[+-]?\d*)',
        content
    )
    if ub_match:
        ub_values = [float(ub_match.group(i)) for i in range(1, 10)]
        data.ub_matrix = np.array(ub_values, dtype=np.float64).reshape(3, 3)

    # Parse CRYSTALLOGRAPHY WAVELENGTH
    # Format: CRYSTALLOGRAPHY WAVELENGTH al1 al2 be
    wavelength_match = re.search(
        r'CRYSTALLOGRAPHY\s+WAVELENGTH\s+([+-]?\d+\.?\d*)',
        content
    )
    if wavelength_match:
        data.wavelength = float(wavelength_match.group(1))

    # Parse pixel size from the detector section
    # Format: PIXELSIZE IN 1X1 BINNING (MM)  0.07500
    pixel_match = re.search(r'PIXELSIZE\s+IN\s+\S+\s+BINNING\s+\(MM\)\s+([+-]?\d+\.?\d*)', content)
    if pixel_match:
        data.pixel_size_mm = float(pixel_match.group(1))

    # Parse ROTATION DETECTORORIENTATION
    # Format: ROTATION DETECTORORIENTATION d1 d2 d3 distanceinmm xorigininpix yorigininpix ...
    detector_match = re.search(
        r'ROTATION\s+DETECTORORIENTATION\s+'
        r'([+-]?\d+\.?\d*)\s+'  # d1
        r'([+-]?\d+\.?\d*)\s+'  # d2
        r'([+-]?\d+\.?\d*)\s+'  # d3
        r'([+-]?\d+\.?\d*)\s+'  # distance in mm
        r'([+-]?\d+\.?\d*)\s+'  # x origin in pix
        r'([+-]?\d+\.?\d*)',    # y origin in pix
        content
    )
    if detector_match:
        data.detector_rot_x1 = float(detector_match.group(1))
        data.detector_rot_x2 = float(detector_match.group(2))
        data.detector_rot_x3 = float(detector_match.group(3))
        data.detector_distance_mm = float(detector_match.group(4))
        data.beam_center_x = float(detector_match.group(5))
        data.beam_center_y = float(detector_match.group(6))

    # Parse ROTATION BEAM
    # Format: ROTATION BEAM b2 b3 ...
    beam_match = re.search(
        r'ROTATION\s+BEAM\s+'
        r'([+-]?\d+\.?\d*)\s+'  # b2
        r'([+-]?\d+\.?\d*)',    # b3
        content
    )
    if beam_match:
        data.beam_rot_x2 = float(beam_match.group(1))
        data.beam_rot_x3 = float(beam_match.group(2))

    # Parse CRYSTALLOGRAPHY ALPHAANGLEINDEG
    # Format: CRYSTALLOGRAPHY ALPHAANGLEINDEG alpha alphapd delta deltapd
    alpha_match = re.search(
        r'CRYSTALLOGRAPHY\s+ALPHAANGLEINDEG\s+([+-]?\d+\.?\d*)',
        content
    )
    if alpha_match:
        data.alpha_angle = float(alpha_match.group(1))

    # Parse CRYSTALLOGRAPHY BETAANGLEINDEG
    # Format: CRYSTALLOGRAPHY BETAANGLEINDEG beta ...
    beta_match = re.search(
        r'CRYSTALLOGRAPHY\s+BETAANGLEINDEG\s+([+-]?\d+\.?\d*)',
        content
    )
    if beta_match:
        data.beta_angle = float(beta_match.group(1))

    # Parse ROTATION ZEROCORRECTION
    # Format: ROTATION ZEROCORRECTION omdeg thdeg kadeg phdeg ...
    zero_match = re.search(
        r'ROTATION\s+ZEROCORRECTION\s+'
        r'([+-]?\d+\.?\d*)\s+'  # omega
        r'([+-]?\d+\.?\d*)\s+'  # theta
        r'([+-]?\d+\.?\d*)\s+'  # kappa
        r'([+-]?\d+\.?\d*)',    # phi
        content
    )
    if zero_match:
        data.omega_zero = float(zero_match.group(1))
        data.theta_zero = float(zero_match.group(2))
        data.kappa_zero = float(zero_match.group(3))
        data.phi_zero = float(zero_match.group(4))

    return data


def parse_img_header_angles(header: dict) -> dict:
    """Extract goniometer angles from an img file header.

    Args:
        header: Dictionary containing image header fields.

    Returns:
        Dictionary with omega_start, omega_end, theta, kappa, phi values.
    """
    result = {
        'omega_start': 0.0,
        'omega_end': 0.0,
        'theta': 0.0,
        'kappa': 0.0,
        'phi': 0.0,
    }

    # Common header key patterns (varies by file format)
    omega_keys = ['Omega start in deg', 'omega', 'OMEGA', 'Omega']
    omega_end_keys = ['Omega end in deg', 'omega_end', 'OMEGA_END']
    theta_keys = ['Theta start in deg', 'theta', 'THETA', 'Theta']
    kappa_keys = ['Kappa start in deg', 'kappa', 'KAPPA', 'Kappa']
    phi_keys = ['Phi start in deg', 'phi', 'PHI', 'Phi']

    for key in omega_keys:
        if key in header:
            try:
                result['omega_start'] = float(header[key])
                break
            except (ValueError, TypeError):
                continue

    for key in omega_end_keys:
        if key in header:
            try:
                result['omega_end'] = float(header[key])
                break
            except (ValueError, TypeError):
                continue

    for key in theta_keys:
        if key in header:
            try:
                result['theta'] = float(header[key])
                break
            except (ValueError, TypeError):
                continue

    for key in kappa_keys:
        if key in header:
            try:
                result['kappa'] = float(header[key])
                break
            except (ValueError, TypeError):
                continue

    for key in phi_keys:
        if key in header:
            try:
                result['phi'] = float(header[key])
                break
            except (ValueError, TypeError):
                continue

    return result
