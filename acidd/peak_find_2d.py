"""General 2-D peak finding for image data.

Two reusable pieces, decoupled from Qt so they can be unit-tested and redeployed
beyond the autocut tool:

* :func:`snap_to_local_max` turns a near-click into a centered one by jumping to
  the brightest pixel in a small window around the click.
* :func:`find_peak_2d` walks a crossing point onto the true 2-D center of a peak
  by alternating perpendicular 1-D fits: fit along X, use that center to place
  the Y cut, fit along Y, re-place the X cut, and so on until the crossing point
  stops moving (sub-pixel convergence).

The 1-D profile sampling is injected as a callable so this module stays free of
the view-model / integration internals.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .peak_fit import PeakFit, fit_pseudo_voigt, peak_stands_out


def snap_to_local_max(data, x, y, radius: int) -> tuple[float, float]:
    """Return the ``(x, y)`` of the brightest pixel within ``radius`` of ``(x, y)``.

    ``data`` is indexed ``[row=y, col=x]``. The search window is clamped to the
    array bounds. Returns the input unchanged if ``data`` is empty, ``radius`` is
    non-positive, or the window holds no finite values.
    """
    if data is None or radius <= 0:
        return float(x), float(y)
    arr = np.asarray(data)
    if arr.ndim != 2 or arr.size == 0:
        return float(x), float(y)
    height, width = arr.shape

    xi = int(round(x))
    yi = int(round(y))
    x0 = max(xi - radius, 0)
    x1 = min(xi + radius + 1, width)
    y0 = max(yi - radius, 0)
    y1 = min(yi + radius + 1, height)
    if x1 <= x0 or y1 <= y0:
        return float(x), float(y)

    window = arr[y0:y1, x0:x1]
    finite = np.isfinite(window)
    if not finite.any():
        return float(x), float(y)

    # Ignore non-finite entries when locating the max.
    masked = np.where(finite, window, -np.inf)
    ry, rx = np.unravel_index(int(np.argmax(masked)), masked.shape)
    return float(x0 + rx), float(y0 + ry)


@dataclass
class Peak2DResult:
    """Outcome of :func:`find_peak_2d`.

    ``fit_x`` / ``fit_y`` are the last 1-D fits along image-X and image-Y at the
    converged crossing point (positions in the profile's distance-along-line
    units, not image pixels).
    """

    x: float
    y: float
    converged: bool
    iterations: int
    fit_x: PeakFit
    fit_y: PeakFit


# Image-X (horizontal) then image-Y (vertical) unit axes walked each iteration.
_AXES = ((1.0, 0.0), (0.0, 1.0))


def find_peak_2d(
    x0,
    y0,
    sample_profile,
    *,
    half_len: float,
    bin_px: float,
    fit_step: float,
    bounds,
    max_iter: int = 6,
    tol: float = 0.1,
    min_points: int = 6,
) -> Peak2DResult | None:
    """Walk ``(x0, y0)`` onto the true 2-D peak center via alternating 1-D fits.

    ``sample_profile(x1, y1, x2, y2, bin_px, step)`` must return
    ``(t, intensities, ux, uy, line_len)`` (the signature of the app's
    ``_sample_profile``) or ``None`` for a degenerate/empty probe. ``bounds`` is
    ``(width, height)`` for clamping probes to the image.

    Returns a :class:`Peak2DResult`, or ``None`` if any axis fails to lock onto a
    peak that stands clear of the profile noise (so the caller can fall back).
    """
    width, height = bounds

    def _clamp(x, y):
        return (min(max(x, 0.0), width - 1.0), min(max(y, 0.0), height - 1.0))

    def _fit_axis(cx, cy, dx, dy):
        """Fit the 1-D peak along ``(dx, dy)`` through ``(cx, cy)``; return the
        new along-axis 2-D point and the fit, or ``None`` if no peak stands out."""
        x1, y1 = _clamp(cx - half_len * dx, cy - half_len * dy)
        x2, y2 = _clamp(cx + half_len * dx, cy + half_len * dy)
        sample = sample_profile(x1, y1, x2, y2, bin_px, fit_step)
        if sample is None:
            return None
        t, intensities, ux, uy, line_len = sample
        if t.size < min_points:
            return None
        fit = fit_pseudo_voigt(t, intensities)
        if not fit.ok or not (0.0 <= fit.center <= line_len) or fit.fwhm <= 0:
            return None
        if not peak_stands_out(intensities, fit.height):
            return None
        return (x1 + fit.center * ux, y1 + fit.center * uy), fit

    cx, cy = float(x0), float(y0)
    fits: list[PeakFit | None] = [None, None]
    converged = False
    used_iters = 0
    for used_iters in range(1, max_iter + 1):
        start_x, start_y = cx, cy
        for axis_i, (dx, dy) in enumerate(_AXES):
            res = _fit_axis(cx, cy, dx, dy)
            if res is None:
                return None
            (nx, ny), fit = res
            # Only the along-axis coordinate moves; the perpendicular axis's next
            # probe is thereby re-placed on the updated crossing point.
            cx, cy = nx, ny
            fits[axis_i] = fit
        if abs(cx - start_x) + abs(cy - start_y) < tol:
            converged = True
            break

    return Peak2DResult(cx, cy, converged, used_iters, fits[0], fits[1])
