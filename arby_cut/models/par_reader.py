"""Parser for CrysAlisPro ``.par`` parameter files.

The ``.par`` is mostly ASCII with a few binary/extended-character comment lines.
We read it as latin-1 and pull values out line-by-line.  The unit cell and the
UB matrix are the crystallographic quantities of interest; the remaining detector
geometry is used by the goniometer (raw-frame) converter.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Tuple

import numpy as np

from .crystal import UnitCell, reciprocal_cell

__all__ = ["ParGeometry", "read_par", "cell_from_ub"]

# Matches a signed integer/float, optionally in Fortran/E scientific notation.
_FLOAT_RE = re.compile(r"[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?")


def _floats(text: str) -> List[float]:
    return [float(tok) for tok in _FLOAT_RE.findall(text)]


@dataclass(frozen=True)
class ParGeometry:
    """Geometry + crystallography extracted from a CrysAlisPro ``.par`` file."""

    cell: UnitCell
    ub: np.ndarray  # 3x3, Busing-Levy convention, q = UB @ hkl (1/A, no 2pi)
    wavelength: float
    distance_mm: float
    beam_center: Tuple[float, float]  # (x, y) in pixels
    pixel_size_mm: float
    alpha_deg: float  # kappa-arm tilt
    detector_rot_deg: Tuple[float, float, float]  # (d1, d2, d3) about e1/e2/e3
    zero_corr_deg: Tuple[float, float, float, float]  # (omega, theta, kappa, phi)
    beam_tilt_deg: Tuple[float, float]  # (e2, e3)
    source: Optional[str] = None


def cell_from_ub(ub: np.ndarray, wavelength: float = 1.0) -> UnitCell:
    """Derive the direct unit cell from a UB matrix.

    ``G* = (UB)^T (UB)`` is the reciprocal metric (orientation-independent), from
    which the reciprocal cell and then the direct cell follow.

    CrysAlisPro stores UB **lambda-scaled**: ``|UB @ hkl| = lambda / d`` (i.e.
    ``2 sin(theta)``), not ``1/d``.  Pass ``wavelength`` to recover the true cell in
    Angstrom; with the default of 1.0 the returned cell is scaled by ``1/lambda``.
    """

    gstar = (ub.T @ ub) / (wavelength * wavelength)
    a_r = float(np.sqrt(gstar[0, 0]))
    b_r = float(np.sqrt(gstar[1, 1]))
    c_r = float(np.sqrt(gstar[2, 2]))
    cos_ar = gstar[1, 2] / (b_r * c_r)
    cos_br = gstar[0, 2] / (a_r * c_r)
    cos_gr = gstar[0, 1] / (a_r * b_r)
    alpha_r = float(np.degrees(np.arccos(np.clip(cos_ar, -1.0, 1.0))))
    beta_r = float(np.degrees(np.arccos(np.clip(cos_br, -1.0, 1.0))))
    gamma_r = float(np.degrees(np.arccos(np.clip(cos_gr, -1.0, 1.0))))
    # reciprocal_cell is an involution: reciprocal of the reciprocal cell is the
    # direct cell.
    a, b, c, alpha, beta, gamma = reciprocal_cell(
        UnitCell(a_r, b_r, c_r, alpha_r, beta_r, gamma_r)
    )
    return UnitCell(a, b, c, alpha, beta, gamma)


def _find_line(lines: List[str], key: str) -> Optional[str]:
    """Return the first *data* line starting with ``key``.

    CrysAlisPro ``.par`` files precede each data line with a description line that
    begins with a non-ASCII comment byte and repeats the keyword followed by the
    field names (e.g. ``<comment> CRYSTALLOGRAPHY UB ub11 ub12 ...``).  Matching on
    ``startswith`` skips those so we read values, not the ``ub11`` style labels.
    """

    key = key.strip()
    for line in lines:
        if line.lstrip().startswith(key):
            return line
    return None


def _parse_cell(lines: List[str]) -> Optional[UnitCell]:
    """Parse the ``CELL INFORMATION`` comment block, if present.

    Format (each value followed by its sigma in parentheses)::

        CELL INFORMATION
              3.42978 ( 0.00044 )  3.42983 ( 0.00056 )  12.57058 ( 0.01068 )
             90.03528 ( 0.03595 ) 89.93705 ( 0.03140 ) 119.98783 ( 0.01520 )
    """

    for i, line in enumerate(lines):
        if "CELL INFORMATION" in line:
            after = lines[i + 1 : i + 4]
            lengths: List[float] = []
            angles: List[float] = []
            for row in after:
                vals = _floats(row)
                if len(vals) >= 6 and not lengths:
                    lengths = vals[0:6:2]  # a, b, c (skip sigmas)
                elif len(vals) >= 6 and not angles:
                    angles = vals[0:6:2]  # alpha, beta, gamma
                    break
            if len(lengths) == 3 and len(angles) == 3:
                return UnitCell(*lengths, *angles)
    return None


def read_par(path: str | Path) -> ParGeometry:
    """Read a CrysAlisPro ``.par`` file into a :class:`ParGeometry`."""

    path = Path(path)
    text = path.read_text(encoding="latin-1", errors="replace")
    lines = text.splitlines()

    ub_line = _find_line(lines, "CRYSTALLOGRAPHY UB ")
    if ub_line is None:
        raise ValueError(f"No 'CRYSTALLOGRAPHY UB' line found in {path}")
    ub_vals = _floats(ub_line.split("UB", 1)[1])
    if len(ub_vals) < 9:
        raise ValueError(f"Malformed UB line in {path!s}: {ub_line!r}")
    ub = np.array(ub_vals[:9], dtype=np.float64).reshape(3, 3)

    wavelength = 0.0
    wl_line = _find_line(lines, "CRYSTALLOGRAPHY WAVELENGTH")
    if wl_line is not None:
        wl_vals = _floats(wl_line.split("WAVELENGTH", 1)[1])
        if wl_vals:
            wavelength = wl_vals[0]

    cell = _parse_cell(lines)
    if cell is None:
        cell = cell_from_ub(ub, wavelength or 1.0)

    distance_mm = 0.0
    beam_center = (0.0, 0.0)
    detector_rot = (0.0, 0.0, 0.0)
    det_line = _find_line(lines, "ROTATION DETECTORORIENTATION")
    if det_line is not None:
        d = _floats(det_line.split("DETECTORORIENTATION", 1)[1])
        if len(d) >= 6:
            detector_rot = (d[0], d[1], d[2])
            distance_mm = d[3]
            beam_center = (d[4], d[5])

    alpha_deg = 50.0
    alpha_line = _find_line(lines, "CRYSTALLOGRAPHY ALPHAANGLEINDEG")
    if alpha_line is not None:
        a_vals = _floats(alpha_line.split("ALPHAANGLEINDEG", 1)[1])
        if a_vals:
            alpha_deg = a_vals[0]

    beam_tilt = (0.0, 0.0)
    beam_line = _find_line(lines, "ROTATION BEAM ")
    if beam_line is not None:
        b_vals = _floats(beam_line.split("BEAM", 1)[1])
        if len(b_vals) >= 2:
            beam_tilt = (b_vals[0], b_vals[1])

    zero_corr = (0.0, 0.0, 0.0, 0.0)
    zc_line = _find_line(lines, "ROTATION ZEROCORRECTION")
    if zc_line is not None:
        z = _floats(zc_line.split("ZEROCORRECTION", 1)[1])
        if len(z) >= 4:
            zero_corr = (z[0], z[1], z[2], z[3])

    pixel_size_mm = 0.075
    px_line = _find_line(lines, "PIXELSIZE IN 1X1 BINNING")
    if px_line is not None:
        # value follows the "(MM)" token
        m = re.search(r"\(MM\)\s*([-+]?\d*\.?\d+)", px_line)
        if m:
            pixel_size_mm = float(m.group(1))

    return ParGeometry(
        cell=cell,
        ub=ub,
        wavelength=wavelength,
        distance_mm=distance_mm,
        beam_center=beam_center,
        pixel_size_mm=pixel_size_mm,
        alpha_deg=alpha_deg,
        detector_rot_deg=detector_rot,
        zero_corr_deg=zero_corr,
        beam_tilt_deg=beam_tilt,
        source=str(path),
    )
