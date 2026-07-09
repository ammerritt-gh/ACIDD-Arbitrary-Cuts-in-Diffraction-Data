"""Convert detector/reciprocal-layer pixels into HKL coordinates.

Two converter models are provided:

* :class:`AffinePlaneConverter` (primary) - for CrysAlisPro **unwarp reciprocal-space
  layers** (the ``unwarp/*.img`` files).  Pixel -> HKL is a fixed affine map defined by
  the sibling ``.dcunwarp`` (origin ``Os`` + in-plane reciprocal directions ``L1``/``L2``)
  and the scan ``.par`` (unit cell -> Busing-Levy ``B``).
* :class:`GoniometerConverter` (secondary) - for **raw rotation frames** (``.esperanto``);
  implements ``h = (UB)^-1 R^-1 (k_f - k_i)`` per ``docs/dev/Conversion_Report.md``.

The legacy :class:`PixelConverter` (naive ``Q = k_f - k_i``) is kept only for backward
compatibility / tests; it is no longer the default.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Sequence, Tuple

import numpy as np

from .crystal import (
    UnitCell,
    b_matrix,
    classify_crystal_system,
    laue_class_name,
)
from .dcunwarp_reader import UnwarpLayer, match_image_layer, read_dcunwarp
from .par_reader import ParGeometry, read_par

__all__ = [
    "DetectorGeometry",
    "PixelConverter",
    "PixelConverterError",
    "AffinePlaneConverter",
    "GoniometerConverter",
    "build_converter_for_img",
    "detect_peaks",
    "get_default_converter",
]


class PixelConverterError(RuntimeError):
    """Raised when a pixel cannot be converted into a reciprocal-space vector."""


@dataclass(frozen=True)
class DetectorGeometry:
    """Container for detector and beamline parameters."""

    pixel_size_mm: float
    x_beam_pixels: float
    y_beam_pixels: float
    detector_distance_mm: float
    wavelength_angstrom: float
    UB_matrix: np.ndarray


class _GridMixin:
    """Adds ``grid_to_hkl`` on top of a vectorised ``map_pixels`` implementation."""

    def map_pixels(self, xs: np.ndarray, ys: np.ndarray) -> np.ndarray:  # pragma: no cover
        raise NotImplementedError

    def pixel_to_hkl(self, x: float, y: float) -> Tuple[float, float, float]:
        hkl = self.map_pixels(np.array([x], dtype=np.float64), np.array([y], dtype=np.float64))[0]
        return float(hkl[0]), float(hkl[1]), float(hkl[2])

    def grid_to_hkl(self, width: int, height: int) -> np.ndarray:
        xs = np.arange(width, dtype=np.float64)
        ys = np.arange(height, dtype=np.float64)
        gx, gy = np.meshgrid(xs, ys)
        flat = self.map_pixels(gx.ravel(), gy.ravel())
        return flat.reshape(height, width, 3)


# --------------------------------------------------------------------------- #
# Primary: affine reciprocal-layer converter
# --------------------------------------------------------------------------- #


def _format_hkl_direction(vec: np.ndarray, rel_tol: float = 0.1) -> str:
    """Format a reciprocal direction as a short axis label (``H``, ``H+K``, ...)."""

    vec = np.asarray(vec, dtype=np.float64)
    m = float(np.max(np.abs(vec)))
    if m < 1e-30:
        return "0"
    parts: List[str] = []
    for name, comp in zip("HKL", vec):
        if abs(comp) >= rel_tol * m:
            sign = "-" if comp < 0 else ("+" if parts else "")
            parts.append(f"{sign}{name}")
    return "".join(parts) if parts else "0"


class AffinePlaneConverter(_GridMixin):
    """Affine pixel -> HKL map for a CrysAlisPro unwarp reciprocal-space layer.

    The layer is an orthonormal reciprocal (1/A) rendering centred on ``Os``:
    image-X runs along reciprocal direction ``L1`` and image-Y along the in-plane
    component of ``L2``.  For a pixel ``(x, y)``::

        q   = (x - cx)/S * xhat + (y - cy)/S * yhat        # 1/A, in the plane
        hkl = Os + B^-1 @ q

    where ``xhat``/``yhat`` are the orthonormal in-plane 1/A axes derived from
    ``B @ L1`` and ``B @ L2``, and ``S`` is the pixel-per-1/A scale.
    """

    def __init__(
        self,
        Os: Sequence[float],
        L1: Sequence[float],
        L2: Sequence[float],
        B: np.ndarray,
        center: Tuple[float, float],
        scale: float,
        cell: Optional[UnitCell] = None,
        layer: Optional[UnwarpLayer] = None,
    ) -> None:
        self.Os = np.asarray(Os, dtype=np.float64)
        self.L1 = np.asarray(L1, dtype=np.float64)
        self.L2 = np.asarray(L2, dtype=np.float64)
        self.B = np.asarray(B, dtype=np.float64)
        self.B_inv = np.linalg.inv(self.B)
        self.center = (float(center[0]), float(center[1]))
        self.scale = float(scale)
        # Retained for display/derived geometry (crystal system, axis labels,
        # Laue class); not needed by the core pixel->HKL map itself.
        self.cell = cell
        self.layer = layer

        u1 = self.B @ self.L1
        u2 = self.B @ self.L2
        n1 = np.linalg.norm(u1)
        if n1 == 0.0:
            raise PixelConverterError("Layer L1 maps to a zero reciprocal vector.")
        self.x_hat = u1 / n1
        v2 = u2 - np.dot(u2, self.x_hat) * self.x_hat
        n2 = np.linalg.norm(v2)
        if n2 == 0.0:
            raise PixelConverterError("Layer L1 and L2 are collinear.")
        self.y_hat = v2 / n2

    @classmethod
    def from_layer(
        cls,
        layer: UnwarpLayer,
        cell: UnitCell,
        image_shape: Tuple[int, int],
        scale: Optional[float] = None,
        center: Optional[Tuple[float, float]] = None,
    ) -> "AffinePlaneConverter":
        """Build from a parsed ``.dcunwarp`` layer + unit cell.

        ``image_shape`` is ``(height, width)`` (numpy order).  Default ``center`` is the
        image centre; default ``scale`` is ``width / res`` (the CrysAlisPro convention,
        good to ~2%; use :meth:`calibrate_scale` for an exact fit).
        """

        height, width = image_shape
        if center is None:
            center = (width / 2.0, height / 2.0)
        if scale is None:
            if not layer.res:
                raise PixelConverterError("Layer has no 'res'; cannot default the scale.")
            scale = width / layer.res
        return cls(
            layer.Os, layer.L1, layer.L2, b_matrix(cell), center, scale,
            cell=cell, layer=layer,
        )

    def map_pixels(self, xs: np.ndarray, ys: np.ndarray) -> np.ndarray:
        xs = np.asarray(xs, dtype=np.float64)
        ys = np.asarray(ys, dtype=np.float64)
        a = (xs - self.center[0]) / self.scale
        b = (ys - self.center[1]) / self.scale
        q = a[..., None] * self.x_hat + b[..., None] * self.y_hat  # (..., 3) in 1/A
        return self.Os + q @ self.B_inv.T

    def with_scale(self, scale: float) -> "AffinePlaneConverter":
        return AffinePlaneConverter(
            self.Os, self.L1, self.L2, self.B, self.center, scale,
            cell=self.cell, layer=self.layer,
        )

    # ------------------------------------------------------------------ #
    # Derived geometry (pixel sizes, inverse map, axis labels, L/T)
    # ------------------------------------------------------------------ #

    def pixel_step_hkl(self) -> Tuple[np.ndarray, np.ndarray, float]:
        """Return ``(dHKL_x, dHKL_y, inv_angstrom_per_px)``.

        ``dHKL_x``/``dHKL_y`` are the change in ``(H, K, L)`` for a one-pixel step
        along image-X / image-Y (in reciprocal-lattice units).  Because ``x_hat``
        and ``y_hat`` are unit vectors in 1/A, the pixel is an isotropic
        ``inv_angstrom_per_px`` square in reciprocal Angstrom; the r.l.u. steps
        differ between axes exactly as the cell metric (via ``B_inv``) dictates.
        """

        dhkl_x = (self.B_inv @ self.x_hat) / self.scale
        dhkl_y = (self.B_inv @ self.y_hat) / self.scale
        return dhkl_x, dhkl_y, 1.0 / self.scale

    def hkl_to_pixel(self, hkl: Sequence[float]) -> Tuple[float, float, float]:
        """Inverse map: ``(H, K, L) -> (x, y, out_of_plane_inv_A)``.

        ``out_of_plane_inv_A`` is how far (in 1/A) the requested HKL sits off the
        slice plane; it is ~0 for points that genuinely lie in the layer and can be
        used to warn/snap when a user types an off-plane HKL.
        """

        h = np.asarray(hkl, dtype=np.float64)
        q = self.B @ (h - self.Os)  # reciprocal offset from the layer origin, 1/A
        a = float(np.dot(q, self.x_hat))
        b = float(np.dot(q, self.y_hat))
        x = a * self.scale + self.center[0]
        y = b * self.scale + self.center[1]
        residual = q - a * self.x_hat - b * self.y_hat
        return x, y, float(np.linalg.norm(residual))

    def hkl_delta_per_pixel(self, dx: float, dy: float) -> np.ndarray:
        """ΔHKL for a one-pixel step along the (unit) pixel direction ``(dx, dy)``."""

        phys = (dx * self.x_hat + dy * self.y_hat) / self.scale  # 1/A
        return self.B_inv @ phys

    def rlu_per_pixel_along(self, dx: float, dy: float) -> float:
        """Reciprocal-lattice distance covered per pixel along direction ``(dx, dy)``.

        ``(dx, dy)`` should be a unit pixel vector.  Returns the Euclidean norm of
        the ΔHKL vector, which reduces to the per-pixel step of a single Miller
        index when the direction is axis-aligned.
        """

        return float(np.linalg.norm(self.hkl_delta_per_pixel(dx, dy)))

    def fixed_index(self, rel_tol: float = 1e-3) -> Optional[int]:
        """Index (0/1/2 -> H/K/L) of the Miller component held constant on the layer.

        Returns ``None`` if no single component is fixed (an oblique/skew layer).
        """

        dx, dy, _ = self.pixel_step_hkl()
        scale_ref = max(float(np.max(np.abs(dx))), float(np.max(np.abs(dy))), 1e-30)
        thr = rel_tol * scale_ref
        for i in range(3):
            if abs(dx[i]) < thr and abs(dy[i]) < thr:
                return i
        return None

    def axis_hkl_labels(self) -> dict:
        """Human labels tying image axes to reciprocal directions.

        Returns a dict with ``x``/``y`` short labels (e.g. ``"H"``, ``"H+K"``),
        the full ``x_vec``/``y_vec`` per-pixel r.l.u. steps, and ``fixed`` (e.g.
        ``"L = 0.000"``) or ``None``.
        """

        dhkl_x, dhkl_y, _ = self.pixel_step_hkl()
        fixed_i = self.fixed_index()
        fixed = None
        if fixed_i is not None:
            fixed = f"{'HKL'[fixed_i]} = {self.Os[fixed_i]:.3f}"
        return {
            "x": _format_hkl_direction(dhkl_x),
            "y": _format_hkl_direction(dhkl_y),
            "x_vec": dhkl_x,
            "y_vec": dhkl_y,
            "fixed": fixed,
        }

    def inplane_radial_norm(self, xc: float, yc: float) -> float:
        """In-plane distance (1/A) from the reciprocal origin (0,0,0) at a pixel.

        This is the magnitude of the in-plane projection of ``Q = B @ hkl`` -- the
        same quantity whose direction :meth:`radial_transverse` returns as ``L``.
        It goes to zero at the in-plane radial origin, where the longitudinal and
        transverse directions become undefined; multiply by ``self.scale`` to get a
        pixel radius for a near-origin guard.
        """

        h = np.asarray(self.pixel_to_hkl(xc, yc), dtype=np.float64)
        Q = self.B @ h
        return float(np.hypot(float(np.dot(Q, self.x_hat)), float(np.dot(Q, self.y_hat))))

    def radial_transverse(self, xc: float, yc: float) -> Tuple[np.ndarray, np.ndarray, float]:
        """In-plane longitudinal / transverse directions at a pixel.

        ``L`` points along the in-plane projection of the radial direction from the
        reciprocal origin (0,0,0) to the pixel; ``T`` is perpendicular to it within
        the slice.  Both are returned as unit *pixel-space* directions (pixel and
        reciprocal-Angstrom axes are related by a uniform scale, so an in-plane
        physical direction maps to the same pixel direction).  ``tilt_deg`` is the
        angle between the true radial direction and the slice plane -- how good the
        L/T approximation is for a slice that doesn't contain the origin.
        """

        h = np.asarray(self.pixel_to_hkl(xc, yc), dtype=np.float64)
        Q = self.B @ h  # absolute reciprocal position from (0,0,0), 1/A
        a = float(np.dot(Q, self.x_hat))
        b = float(np.dot(Q, self.y_hat))
        par_norm = float(np.hypot(a, b))
        if par_norm < 1e-12:
            l_dir = np.array([1.0, 0.0])  # radial is essentially out-of-plane here
        else:
            l_dir = np.array([a, b]) / par_norm
        t_dir = np.array([-l_dir[1], l_dir[0]])

        q_norm = float(np.linalg.norm(Q))
        if q_norm < 1e-12:
            tilt_deg = 0.0
        else:
            out_of_plane = float(np.sqrt(max(0.0, q_norm * q_norm - par_norm * par_norm)))
            tilt_deg = float(np.degrees(np.arcsin(np.clip(out_of_plane / q_norm, 0.0, 1.0))))
        return l_dir, t_dir, tilt_deg

    def inplane_axis_dirs(
        self,
    ) -> Optional[Tuple[np.ndarray, np.ndarray, int, int]]:
        """In-plane crystallographic axis directions of the slice.

        Returns ``(u_dir, v_dir, u_index, v_index)`` where ``u_dir``/``v_dir`` are
        unit *pixel-space* vectors along the two free Miller indices of the layer
        (the ones :meth:`fixed_index` does not hold constant), and
        ``u_index``/``v_index`` are those Miller-index positions (0/1/2 -> H/K/L),
        in ascending order.  Returns ``None`` when the layer has no single fixed
        index (an oblique/skew layer) or the axis directions are degenerate.

        Unlike :meth:`radial_transverse`, these directions are constant across the
        whole slice (the pixel<->HKL map is affine), so no pixel argument is
        needed.  For a hexagonal cell the two directions are 120 deg apart in pixel
        space -- that non-perpendicularity is physically correct.
        """
        fi = self.fixed_index()
        if fi is None:
            return None
        free = [i for i in range(3) if i != fi]
        u_index, v_index = free[0], free[1]

        p0 = np.array(self.hkl_to_pixel(self.Os)[:2], dtype=np.float64)
        dirs = []
        for idx in (u_index, v_index):
            target = np.array(self.Os, dtype=np.float64)
            target[idx] += 1.0
            p1 = np.array(self.hkl_to_pixel(target)[:2], dtype=np.float64)
            vec = p1 - p0
            norm = float(np.hypot(vec[0], vec[1]))
            if norm < 1e-9:
                return None
            dirs.append(vec / norm)
        return dirs[0], dirs[1], u_index, v_index

    def crystal_system(self) -> Optional[str]:
        """Crystal system classified from the stored cell (``None`` if unknown)."""

        if self.cell is None:
            return None
        return classify_crystal_system(self.cell)

    def laue_class(self) -> Optional[str]:
        """Laue-class symbol from the stored layer's ``lauecode`` (``None`` if unknown)."""

        code = getattr(self.layer, "lauecode", None)
        return laue_class_name(code)

    def calibrate_scale(self, peaks_xy: np.ndarray, tol: float = 0.25) -> float:
        """Refine ``scale`` so detected Bragg peaks land on integer HKL.

        ``peaks_xy`` is an ``(N, 2)`` array of peak pixel coordinates (x, y).  Peaks
        whose current HKL is within ``tol`` of an integer (and not the origin) are used
        to least-squares fit a single scale factor.  Returns the refined scale; raises
        if too few peaks qualify.
        """

        peaks_xy = np.asarray(peaks_xy, dtype=np.float64)
        hkl = self.map_pixels(peaks_xy[:, 0], peaks_xy[:, 1])
        hkl_int = np.round(hkl)
        resid = np.abs(hkl - hkl_int).max(axis=1)
        keep = (resid < tol) & (np.abs(hkl_int).sum(axis=1) > 0)
        if keep.sum() < 2:
            raise PixelConverterError("Not enough integer-like peaks to calibrate scale.")

        # Predicted in-plane offset (in 1/A) for the integer HKL of each kept peak.
        dq = (hkl_int[keep] - self.Os) @ self.B.T  # (M, 3) reciprocal vectors
        pred_x = dq @ self.x_hat
        pred_y = dq @ self.y_hat
        dpix_x = peaks_xy[keep, 0] - self.center[0]
        dpix_y = peaks_xy[keep, 1] - self.center[1]
        num = np.dot(dpix_x, pred_x) + np.dot(dpix_y, pred_y)
        den = np.dot(pred_x, pred_x) + np.dot(pred_y, pred_y)
        if den == 0.0:
            raise PixelConverterError("Degenerate peak geometry during calibration.")
        return float(num / den)


# --------------------------------------------------------------------------- #
# Secondary: goniometer (raw-frame) converter
# --------------------------------------------------------------------------- #


def _rot(axis: np.ndarray, angle_rad: float) -> np.ndarray:
    """Right-handed rotation matrix about a unit ``axis`` (Rodrigues)."""

    axis = axis / np.linalg.norm(axis)
    c, s = np.cos(angle_rad), np.sin(angle_rad)
    x, y, z = axis
    return np.array(
        [
            [c + x * x * (1 - c), x * y * (1 - c) - z * s, x * z * (1 - c) + y * s],
            [y * x * (1 - c) + z * s, c + y * y * (1 - c), y * z * (1 - c) - x * s],
            [z * x * (1 - c) - y * s, z * y * (1 - c) + x * s, c + z * z * (1 - c)],
        ],
        dtype=np.float64,
    )


class GoniometerConverter(_GridMixin):
    """Raw-frame pixel -> HKL via ``h = (UB)^-1 R^-1 (k_f - k_i)``.

    Works in the Oxford-Diffraction e-frame (e1 toward source, e3 up = omega axis,
    e2 = e3 x e1).  Sign conventions follow ``docs/dev/Conversion_Report.md`` and are
    **provisional** beyond the origin test (the beam-centre pixel gives Q = 0 -> hkl = 0
    regardless of rotation sign); full Bragg validation is future work.

    Note: the ``.par`` UB is lambda-scaled, so pass ``ub`` already divided by the
    wavelength (``ub_true = ub_par / lambda``) - see :meth:`from_par`.
    """

    def __init__(
        self,
        ub_true: np.ndarray,
        geometry: DetectorGeometry,
        omega_deg: float = 0.0,
        kappa_deg: float = 0.0,
        phi_deg: float = 0.0,
        alpha_deg: float = 50.0,
    ) -> None:
        self.ub_inv = np.linalg.inv(np.asarray(ub_true, dtype=np.float64))
        self.geometry = geometry
        self.alpha_deg = alpha_deg
        a = np.radians(alpha_deg)
        e3 = np.array([0.0, 0.0, 1.0])
        omega_axis = e3
        kappa_axis = np.array([0.0, np.sin(a), np.cos(a)])
        phi_axis = e3
        # CrysAlisPro omega/phi are clockwise looking down -> negative about +e3 (up).
        R = (
            _rot(omega_axis, -np.radians(omega_deg))
            @ _rot(kappa_axis, -np.radians(kappa_deg))
            @ _rot(phi_axis, -np.radians(phi_deg))
        )
        self.R_inv = R.T

    @classmethod
    def from_par(
        cls,
        par: ParGeometry,
        omega_deg: float,
        kappa_deg: float = 0.0,
        phi_deg: float = 0.0,
    ) -> "GoniometerConverter":
        wl = par.wavelength or 1.0
        ub_true = par.ub / wl
        geom = DetectorGeometry(
            pixel_size_mm=par.pixel_size_mm,
            x_beam_pixels=par.beam_center[0],
            y_beam_pixels=par.beam_center[1],
            detector_distance_mm=par.distance_mm,
            wavelength_angstrom=wl,
            UB_matrix=ub_true,
        )
        return cls(ub_true, geom, omega_deg, kappa_deg, phi_deg, par.alpha_deg)

    def map_pixels(self, xs: np.ndarray, ys: np.ndarray) -> np.ndarray:
        g = self.geometry
        xs = np.asarray(xs, dtype=np.float64)
        ys = np.asarray(ys, dtype=np.float64)
        # Detector plane in the e-frame: image-x -> e2, image-y -> -e3, normal -> -e1.
        dx = (xs - g.x_beam_pixels) * g.pixel_size_mm
        dy = (ys - g.y_beam_pixels) * g.pixel_size_mm
        zeros = np.zeros_like(dx)
        p = np.stack([-np.full_like(dx, g.detector_distance_mm), dx, -dy], axis=-1)
        norm = np.linalg.norm(p, axis=-1, keepdims=True)
        k_f = p / (g.wavelength_angstrom * norm)
        k_i = np.array([-1.0, 0.0, 0.0]) / g.wavelength_angstrom
        q_lab = k_f - k_i
        q_rot = q_lab @ self.R_inv.T
        return q_rot @ self.ub_inv.T


# --------------------------------------------------------------------------- #
# Legacy generic converter (kept for backward compatibility)
# --------------------------------------------------------------------------- #


class PixelConverter:
    """Legacy converter: ``Q = k_f - k_i``; ``HKL = UB^-1 Q`` (no goniometer).

    Deprecated - kept so existing imports/tests keep working.  Prefer
    :class:`AffinePlaneConverter` / :class:`GoniometerConverter`.
    """

    def __init__(self, geometry: DetectorGeometry) -> None:
        self.geometry = geometry
        self._ub_inv = np.linalg.inv(geometry.UB_matrix)

    def _pixel_direction(self, i: float, j: float) -> np.ndarray:
        g = self.geometry
        x_mm = (i - g.x_beam_pixels) * g.pixel_size_mm
        y_mm = (j - g.y_beam_pixels) * g.pixel_size_mm
        z_mm = g.detector_distance_mm
        return np.array([x_mm, y_mm, z_mm], dtype=np.float64)

    def pixel_to_q(self, i: float, j: float) -> np.ndarray:
        direction = self._pixel_direction(i, j)
        norm = np.linalg.norm(direction)
        if norm == 0.0:
            raise PixelConverterError("Detector direction vector has zero length.")
        wavelength = self.geometry.wavelength_angstrom
        k_f = direction / (wavelength * norm)
        k_i = np.array([0.0, 0.0, 1.0 / wavelength], dtype=np.float64)
        return k_f - k_i

    def pixel_to_hkl(self, i: float, j: float) -> Tuple[float, float, float]:
        q_vec = self.pixel_to_q(i, j)
        hkl = self._ub_inv @ q_vec
        return float(hkl[0]), float(hkl[1]), float(hkl[2])

    def grid_to_hkl(self, width: int, height: int) -> np.ndarray:
        xs = (np.arange(width, dtype=np.float64) - self.geometry.x_beam_pixels) * self.geometry.pixel_size_mm
        ys = (np.arange(height, dtype=np.float64) - self.geometry.y_beam_pixels) * self.geometry.pixel_size_mm
        x_grid, y_grid = np.meshgrid(xs, ys)
        z_grid = np.full_like(x_grid, self.geometry.detector_distance_mm)
        direction = np.stack([x_grid, y_grid, z_grid], axis=-1)
        norms = np.linalg.norm(direction, axis=-1, keepdims=True)
        if np.any(norms == 0):
            raise PixelConverterError("Encountered zero-length direction vector when converting grid.")
        wavelength = self.geometry.wavelength_angstrom
        k_f = direction / (wavelength * norms)
        k_i = np.array([0.0, 0.0, 1.0 / wavelength], dtype=np.float64)
        q = k_f - k_i
        return q @ self._ub_inv.T


# --------------------------------------------------------------------------- #
# Peak detection + converter factory
# --------------------------------------------------------------------------- #


def detect_peaks(
    data: np.ndarray,
    n: int = 60,
    radius: int = 15,
    rel_threshold: float = 0.01,
) -> np.ndarray:
    """Return up to ``n`` bright peak coordinates as an ``(N, 2)`` array of ``(x, y)``.

    Simple greedy non-maximum suppression: brightest-first, dropping any candidate
    within ``radius`` pixels of an already-kept peak.
    """

    data = np.asarray(data, dtype=np.float64)
    thr = rel_threshold * float(data.max())
    ys, xs = np.where(data > thr)
    if xs.size == 0:
        return np.empty((0, 2), dtype=np.float64)
    vals = data[ys, xs]
    order = np.argsort(vals)[::-1]
    kept: List[Tuple[int, int]] = []
    r2 = radius * radius
    for idx in order:
        x, y = int(xs[idx]), int(ys[idx])
        if all((x - kx) ** 2 + (y - ky) ** 2 > r2 for kx, ky in kept):
            kept.append((x, y))
            if len(kept) >= n:
                break
    return np.array(kept, dtype=np.float64)


def _scan_par(start: Path) -> Optional[Path]:
    """Find the nearest ``.par`` walking up from ``start`` (the image's directory)."""

    for folder in [start, *start.parents]:
        pars = sorted(folder.glob("*.par"))
        if pars:
            return pars[0]
        # stop once we climb out of a scan folder tree
        if folder.name.lower().startswith("scan"):
            parent_pars = sorted(folder.glob("*.par"))
            if parent_pars:
                return parent_pars[0]
    return None


def build_converter_for_img(
    img_path: str | Path,
    image_shape: Tuple[int, int],
    overrides: Optional[dict] = None,
    data: Optional[np.ndarray] = None,
):
    """Build the appropriate converter for an opened ``.img``.

    Classifies the file: an unwarp reciprocal-space layer (sibling ``.dcunwarp`` whose
    layer name matches the filename) -> :class:`AffinePlaneConverter`.  Otherwise raises
    (raw-frame goniometer auto-discovery is handled by the caller / future work).

    ``overrides`` may carry explicit ``dcunwarp``/``par`` paths, a ``layer`` name, a
    ``scale``, or a ``center`` for the manual path.  If ``data`` is given (the image
    array) and no explicit ``scale`` override is set, the scale is auto-calibrated from
    Bragg peaks (falling back silently to the ``width/res`` default).  Raises
    :class:`PixelConverterError` when geometry cannot be located.
    """

    overrides = overrides or {}
    img_path = Path(img_path)
    stem = img_path.stem

    dcunwarp_path = overrides.get("dcunwarp")
    if dcunwarp_path is None:
        candidates = sorted(img_path.parent.glob("*.dcunwarp"))
        dcunwarp_path = candidates[0] if candidates else None
    if dcunwarp_path is None:
        raise PixelConverterError(
            f"No .dcunwarp found next to {img_path.name}; cannot build an affine layer converter."
        )

    layers = read_dcunwarp(dcunwarp_path)
    layer_name = overrides.get("layer")
    if layer_name is not None:
        layer = next((l for l in layers if l.name == layer_name), None)
    else:
        layer = match_image_layer(layers, stem)
    if layer is None:
        raise PixelConverterError(
            f"Could not match {img_path.name} to a layer in {Path(dcunwarp_path).name}."
        )

    par_path = overrides.get("par") or _scan_par(img_path.parent)
    if par_path is None:
        raise PixelConverterError(f"No .par found near {img_path}; cannot build B matrix.")
    par = read_par(par_path)

    converter = AffinePlaneConverter.from_layer(
        layer,
        par.cell,
        image_shape,
        scale=overrides.get("scale"),
        center=overrides.get("center"),
    )

    if data is not None and overrides.get("scale") is None:
        try:
            refined = converter.calibrate_scale(detect_peaks(data))
            converter = converter.with_scale(refined)
        except (PixelConverterError, ValueError, np.linalg.LinAlgError):
            pass  # keep the width/res default when calibration is not confident

    return converter


_DEFAULT_CONVERTER: Optional[PixelConverter] = None


def get_default_converter() -> PixelConverter:
    """Return the legacy hardcoded converter (back-compat only)."""

    global _DEFAULT_CONVERTER
    if _DEFAULT_CONVERTER is None:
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
        )
        _DEFAULT_CONVERTER = PixelConverter(geometry)
    return _DEFAULT_CONVERTER
