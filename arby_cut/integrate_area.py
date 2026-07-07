"""2-D circular integration of a peak.

Decoupled from Qt (pure numpy) so it can be unit-tested and reused beyond the UI.

The idea: given a peak center (found upstream by :mod:`arby_cut.peak_find_2d`), grow
a disk outward and watch the mean intensity of each 1-pixel-thick annulus ("shell").
Near the center the shells are bright; as the disk grows past the peak the shell mean
falls and *flattens* onto the background level. The stop radius is where the shell has
flattened -- we have captured the peak and are now only accreting background.

Reported quantities:

* ``raw``  -- straight sum of pixel values inside the final disk.
* ``background`` -- the flattened tail level (per-pixel).
* ``net``  -- ``raw - background * npix``: the background-subtracted integrated
  intensity, i.e. the physically meaningful counts belonging to the reflection.

The tuning constants below are module-level so callers/tests can reason about them.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

# Fraction of the (peak-minus-background) shell height at or below which a shell is
# considered "flat" (background). Smaller = grow further before stopping.
DEFAULT_FLATTEN_FRAC = 0.05
# Number of consecutive flat shells required before stopping (noise robustness).
DEFAULT_PATIENCE = 3
# Never stop before this radius (a couple of pixels), so a single noisy shell near
# the very center cannot end the growth immediately.
DEFAULT_MIN_RADIUS = 2
# Fraction of the outer radius range used to estimate the background tail level.
_BACKGROUND_TAIL_FRAC = 0.25


@dataclass
class AreaResult:
    """Outcome of :func:`expand_radius`.

    ``cx`` / ``cy`` are the (unchanged) center in image-pixel coords. ``radius`` is
    the stop radius in pixels. ``raw`` is the disk sum, ``background`` the per-pixel
    tail level, ``net`` the background-subtracted sum, ``npix`` the pixel count in
    the disk.
    """

    cx: float
    cy: float
    radius: float
    raw: float
    net: float
    background: float
    npix: int


def _disk_mask(width: int, height: int, cx: float, cy: float, r: float):
    """Return ``(ys, xs, bbox)`` pixel indices whose centers lie within ``r`` of
    ``(cx, cy)``, restricted to a clipped bounding box. Empty arrays if none."""
    x0 = max(int(np.floor(cx - r)), 0)
    x1 = min(int(np.ceil(cx + r)) + 1, width)
    y0 = max(int(np.floor(cy - r)), 0)
    y1 = min(int(np.ceil(cy + r)) + 1, height)
    if x1 <= x0 or y1 <= y0:
        return np.array([], dtype=np.int64), np.array([], dtype=np.int64)
    ys = np.arange(y0, y1)
    xs = np.arange(x0, x1)
    gx, gy = np.meshgrid(xs, ys)
    inside = (gx - cx) ** 2 + (gy - cy) ** 2 <= r * r
    return gy[inside], gx[inside]


def disk_sum(data, cx: float, cy: float, r: float) -> tuple[float, int]:
    """Sum pixel values whose centers lie within radius ``r`` of ``(cx, cy)``.

    ``data`` is indexed ``[row=y, col=x]``. Non-finite pixels are ignored (they
    contribute neither to the sum nor to the count). Returns ``(sum, npix)``.
    """
    arr = np.asarray(data)
    if arr.ndim != 2 or arr.size == 0 or r <= 0:
        return 0.0, 0
    height, width = arr.shape
    ys, xs = _disk_mask(width, height, cx, cy, r)
    if ys.size == 0:
        return 0.0, 0
    vals = arr[ys, xs]
    finite = np.isfinite(vals)
    if not finite.any():
        return 0.0, 0
    return float(vals[finite].sum()), int(finite.sum())


def shell_means(data, cx: float, cy: float, r_max: int) -> np.ndarray:
    """Mean pixel value in each 1-pixel annulus ``[r-1, r]`` for ``r = 1..r_max``.

    Returns an array of length ``r_max`` (index ``r-1`` holds shell ``r``). Shells
    with no finite pixels yield ``nan``. ``data`` is indexed ``[row=y, col=x]``.
    """
    arr = np.asarray(data)
    out = np.full(int(r_max), np.nan, dtype=np.float64)
    if arr.ndim != 2 or arr.size == 0 or r_max < 1:
        return out
    height, width = arr.shape

    # Distances over the full bounding box of the largest disk, computed once.
    x0 = max(int(np.floor(cx - r_max)), 0)
    x1 = min(int(np.ceil(cx + r_max)) + 1, width)
    y0 = max(int(np.floor(cy - r_max)), 0)
    y1 = min(int(np.ceil(cy + r_max)) + 1, height)
    if x1 <= x0 or y1 <= y0:
        return out
    xs = np.arange(x0, x1)
    ys = np.arange(y0, y1)
    gx, gy = np.meshgrid(xs, ys)
    dist = np.sqrt((gx - cx) ** 2 + (gy - cy) ** 2)
    vals = arr[y0:y1, x0:x1]
    finite = np.isfinite(vals)

    for r in range(1, int(r_max) + 1):
        shell = finite & (dist > r - 1) & (dist <= r)
        if shell.any():
            out[r - 1] = float(vals[shell].mean())
    return out


def expand_radius(
    data,
    cx: float,
    cy: float,
    *,
    r_max: int,
    flatten_frac: float = DEFAULT_FLATTEN_FRAC,
    patience: int = DEFAULT_PATIENCE,
    min_radius: int = DEFAULT_MIN_RADIUS,
) -> AreaResult:
    """Grow a disk from ``(cx, cy)`` until the shell intensity flattens to background.

    ``r_max`` bounds the growth (should extend into background so the tail estimate
    is valid). See the module docstring for the reported quantities.
    """
    r_max = int(max(r_max, min_radius + 1))
    m = shell_means(data, cx, cy, r_max)

    # Peak level: brightest of the innermost shells.
    inner = m[: min_radius + 1]
    inner = inner[np.isfinite(inner)]
    m0 = float(inner.max()) if inner.size else float(np.nanmax(m)) if np.isfinite(m).any() else 0.0

    # Background: median of the outer tail shells (grown into background).
    tail_start = max(int(r_max * (1.0 - _BACKGROUND_TAIL_FRAC)), min_radius)
    tail = m[tail_start:]
    tail = tail[np.isfinite(tail)]
    background = float(np.median(tail)) if tail.size else 0.0

    height = m0 - background
    # No peak above background: nothing to grow into, so keep the minimal disk.
    stop_r = min_radius if height <= 0 else r_max
    if height > 0:
        threshold = flatten_frac * height
        flat_run = 0
        for r in range(1, r_max + 1):
            val = m[r - 1]
            is_flat = (not np.isfinite(val)) or (val - background <= threshold)
            flat_run = flat_run + 1 if is_flat else 0
            if r >= min_radius and flat_run >= patience:
                # First shell of the sustained flat run is the true edge.
                stop_r = r - patience + 1
                break

    stop_r = max(int(stop_r), min_radius)
    raw, npix = disk_sum(data, cx, cy, stop_r)
    net = raw - background * npix
    return AreaResult(
        cx=float(cx), cy=float(cy), radius=float(stop_r),
        raw=raw, net=net, background=background, npix=npix,
    )
