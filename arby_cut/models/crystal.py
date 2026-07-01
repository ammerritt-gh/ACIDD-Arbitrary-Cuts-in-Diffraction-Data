"""Crystallographic helpers: reciprocal cell, Busing-Levy B matrix, metric tensor.

These are the only crystallographic inputs the affine reciprocal-layer converter
needs.  Everything follows the standard Busing & Levy (1967) convention with **no
2 pi factor**, so ``|B @ hkl| = 1/d_hkl`` in reciprocal Angstrom.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Tuple

import numpy as np

__all__ = [
    "UnitCell",
    "reciprocal_cell",
    "b_matrix",
    "reciprocal_metric",
    "classify_crystal_system",
    "LAUE_CODE_NAMES",
    "laue_class_name",
]

# CrysAlisPro Laue-group codes (as written in the ``.dcunwarp`` ``lauecode`` field)
# mapped to their conventional Laue-class symbol.  Unknown codes fall back to a
# generic label via :func:`laue_class_name`.
LAUE_CODE_NAMES = {
    1: "-1",       # triclinic
    2: "2/m",      # monoclinic
    3: "mmm",      # orthorhombic
    4: "4/m",      # tetragonal
    5: "4/mmm",    # tetragonal
    6: "-3",       # trigonal
    7: "-3m",      # trigonal
    8: "6/m",      # hexagonal
    9: "6/mmm",    # hexagonal
    10: "m-3",     # cubic
    11: "m-3m",    # cubic
}


@dataclass(frozen=True)
class UnitCell:
    """Direct-space unit cell.  Angles are in degrees, lengths in Angstrom."""

    a: float
    b: float
    c: float
    alpha: float
    beta: float
    gamma: float

    def as_tuple(self) -> Tuple[float, float, float, float, float, float]:
        return (self.a, self.b, self.c, self.alpha, self.beta, self.gamma)

    def volume(self) -> float:
        ca, cb, cg = (np.cos(np.radians(x)) for x in (self.alpha, self.beta, self.gamma))
        return float(
            self.a
            * self.b
            * self.c
            * np.sqrt(max(0.0, 1.0 - ca * ca - cb * cb - cg * cg + 2.0 * ca * cb * cg))
        )


def reciprocal_cell(cell: UnitCell) -> Tuple[float, float, float, float, float, float]:
    """Return the reciprocal cell ``(a*, b*, c*, alpha*, beta*, gamma*)``.

    Lengths are in reciprocal Angstrom, angles in degrees (no 2 pi factor).
    """

    a, b, c, alpha, beta, gamma = cell.as_tuple()
    ar, br, gr = np.radians(alpha), np.radians(beta), np.radians(gamma)
    sa, sb, sg = np.sin(ar), np.sin(br), np.sin(gr)
    ca, cb, cg = np.cos(ar), np.cos(br), np.cos(gr)

    vol = cell.volume()
    if vol <= 0.0:
        raise ValueError("Degenerate unit cell (non-positive volume).")

    a_r = b * c * sa / vol
    b_r = a * c * sb / vol
    c_r = a * b * sg / vol

    cos_ar = (cb * cg - ca) / (sb * sg)
    cos_br = (ca * cg - cb) / (sa * sg)
    cos_gr = (ca * cb - cg) / (sa * sb)

    alpha_r = np.degrees(np.arccos(np.clip(cos_ar, -1.0, 1.0)))
    beta_r = np.degrees(np.arccos(np.clip(cos_br, -1.0, 1.0)))
    gamma_r = np.degrees(np.arccos(np.clip(cos_gr, -1.0, 1.0)))

    return (float(a_r), float(b_r), float(c_r), float(alpha_r), float(beta_r), float(gamma_r))


def b_matrix(cell: UnitCell) -> np.ndarray:
    """Busing-Levy B matrix mapping ``hkl`` to a Cartesian reciprocal frame (1/A).

    a* lies along x; b* lies in the x-y plane.  ``|B @ hkl| = 1/d_hkl``.
    """

    a_r, b_r, c_r, alpha_r, beta_r, gamma_r = reciprocal_cell(cell)
    c = cell.c  # real-space c length enters the (2,2) element

    cos_beta_r = np.cos(np.radians(beta_r))
    cos_gamma_r = np.cos(np.radians(gamma_r))
    sin_beta_r = np.sin(np.radians(beta_r))
    sin_gamma_r = np.sin(np.radians(gamma_r))
    cos_alpha = np.cos(np.radians(cell.alpha))  # direct-space alpha

    return np.array(
        [
            [a_r, b_r * cos_gamma_r, c_r * cos_beta_r],
            [0.0, b_r * sin_gamma_r, -c_r * sin_beta_r * cos_alpha],
            [0.0, 0.0, 1.0 / c],
        ],
        dtype=np.float64,
    )


def reciprocal_metric(cell: UnitCell) -> np.ndarray:
    """Reciprocal metric tensor ``G*`` so that ``|Q|^2 = h^T G* h`` (1/A^2)."""

    B = b_matrix(cell)
    return B.T @ B


def classify_crystal_system(
    cell: UnitCell,
    length_tol: float = 1e-2,
    angle_tol: float = 0.5,
) -> str:
    """Classify a unit cell into its crystal system from the cell metric.

    Uses relative tolerances so pseudo-symmetric refined cells (e.g. a hexagonal
    cell whose refined angles are 89.9/120.1 deg) still classify sensibly.
    ``length_tol`` is a *relative* tolerance on edge lengths; ``angle_tol`` is an
    absolute tolerance in degrees.  Returns one of ``cubic``, ``hexagonal``,
    ``trigonal``, ``tetragonal``, ``orthorhombic``, ``monoclinic``, ``triclinic``.
    """

    a, b, c, alpha, beta, gamma = cell.as_tuple()

    def len_eq(x: float, y: float) -> bool:
        return abs(x - y) <= length_tol * max(abs(x), abs(y), 1e-9)

    def ang_eq(x: float, y: float) -> bool:
        return abs(x - y) <= angle_tol

    ab = len_eq(a, b)
    bc = len_eq(b, c)
    ac = len_eq(a, c)
    all_len_eq = ab and bc and ac

    alpha90 = ang_eq(alpha, 90.0)
    beta90 = ang_eq(beta, 90.0)
    gamma90 = ang_eq(gamma, 90.0)
    all_90 = alpha90 and beta90 and gamma90
    gamma120 = ang_eq(gamma, 120.0)

    if all_len_eq and all_90:
        return "cubic"
    if ab and alpha90 and beta90 and gamma120:
        return "hexagonal"
    if all_len_eq and ang_eq(alpha, beta) and ang_eq(beta, gamma) and not all_90:
        return "trigonal"  # rhombohedral setting
    if ab and all_90:
        return "tetragonal"
    if all_90:
        return "orthorhombic"
    # Monoclinic: exactly one angle differs from 90 (either setting).
    ninety_count = sum((alpha90, beta90, gamma90))
    if ninety_count == 2:
        return "monoclinic"
    return "triclinic"


def laue_class_name(lauecode: Optional[int]) -> Optional[str]:
    """Return the Laue-class symbol for a CrysAlisPro ``lauecode`` (or ``None``)."""

    if lauecode is None:
        return None
    return LAUE_CODE_NAMES.get(int(lauecode))
