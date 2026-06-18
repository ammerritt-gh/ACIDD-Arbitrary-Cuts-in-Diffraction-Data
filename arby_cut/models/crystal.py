"""Crystallographic helpers: reciprocal cell, Busing-Levy B matrix, metric tensor.

These are the only crystallographic inputs the affine reciprocal-layer converter
needs.  Everything follows the standard Busing & Levy (1967) convention with **no
2 pi factor**, so ``|B @ hkl| = 1/d_hkl`` in reciprocal Angstrom.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Tuple

import numpy as np

__all__ = ["UnitCell", "reciprocal_cell", "b_matrix", "reciprocal_metric"]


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
