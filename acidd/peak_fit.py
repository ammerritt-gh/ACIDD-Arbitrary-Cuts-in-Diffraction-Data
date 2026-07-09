"""Lightweight 1-D peak fitting for cut profiles.

A pseudo-Voigt (linear blend of a Gaussian and a Lorentzian sharing a common
FWHM) plus a constant background is fit to an intensity profile to recover the
peak's center and width. ``scipy.optimize.curve_fit`` is used when available;
if scipy is missing or the fit fails to converge, a numpy-only estimate
(centroid + half-max crossings) is returned instead so the caller always gets a
usable center/width.

Pure numpy/scipy (no Qt) so it is unit-testable in isolation.
"""

from __future__ import annotations

import math
import warnings
from dataclasses import dataclass

import numpy as np

_FWHM_TO_SIGMA = 1.0 / (2.0 * math.sqrt(2.0 * math.log(2.0)))


def pseudo_voigt(x, height, center, fwhm, eta):
    """Pseudo-Voigt peak: ``(1-eta)*Gaussian + eta*Lorentzian``.

    Both components peak at ``height`` at ``center`` and share ``fwhm``.
    ``eta`` in [0, 1] blends Gaussian (0) to Lorentzian (1).
    """
    x = np.asarray(x, dtype=float)
    fwhm = max(float(fwhm), 1e-12)
    sigma = fwhm * _FWHM_TO_SIGMA
    gamma = fwhm / 2.0
    gauss = np.exp(-0.5 * ((x - center) / sigma) ** 2)
    lorentz = gamma * gamma / ((x - center) ** 2 + gamma * gamma)
    return height * ((1.0 - eta) * gauss + eta * lorentz)


def pseudo_voigt_area(height, fwhm, eta) -> float:
    """Integrated intensity (area) of a :func:`pseudo_voigt` peak.

    Analytic integral of ``(1-eta)*Gaussian + eta*Lorentzian`` over all ``x``:
    the Gaussian contributes ``height*sigma*sqrt(2*pi)`` and the Lorentzian
    ``height*gamma*pi``, with ``sigma = fwhm*_FWHM_TO_SIGMA`` and ``gamma = fwhm/2``.
    """
    height = float(height)
    fwhm = float(fwhm)
    eta = float(eta)
    gauss_area = _FWHM_TO_SIGMA * math.sqrt(2.0 * math.pi)  # per unit height*fwhm
    lorentz_area = math.pi / 2.0  # per unit height*fwhm (gamma = fwhm/2)
    return height * fwhm * ((1.0 - eta) * gauss_area + eta * lorentz_area)


@dataclass
class PeakFit:
    """Result of a peak fit. Positions/widths are in the ``x`` units passed in."""

    center: float
    height: float
    fwhm: float
    eta: float
    background: float
    ok: bool
    method: str  # 'pseudo_voigt' (converged fit) or 'estimate' (numpy fallback)
    # 1-sigma standard errors on each fitted parameter, in the ``x`` units passed
    # in. NaN when unavailable (numpy 'estimate' fallback or a singular covariance).
    center_err: float = float("nan")
    height_err: float = float("nan")
    fwhm_err: float = float("nan")
    eta_err: float = float("nan")
    background_err: float = float("nan")

    def curve(self, xq) -> np.ndarray:
        """Evaluate the fitted model (peak + background) at ``xq``."""
        return pseudo_voigt(xq, self.height, self.center, self.fwhm, self.eta) + self.background


def _estimate_fwhm(x: np.ndarray, y: np.ndarray, center: float, baseline: float, peak: float) -> float:
    """Estimate FWHM by interpolating the half-max crossings on each side of the peak.

    Interpolation (rather than snapping to sample positions) matters for steep,
    coarsely-sampled peaks: the sample-position width can underestimate the true
    width several-fold and mislead the optimiser's initial guess.
    """
    span = float(x.max() - x.min())
    fallback = span / 4.0 if span > 0 else 1.0
    amp = peak - baseline
    if amp <= 0:
        return fallback
    half = baseline + amp / 2.0
    imax = int(np.argmax(y))

    # Walk left/right from the apex to the first half-max crossing and interpolate.
    xl = float(x[0])
    for i in range(imax, 0, -1):
        if y[i] >= half > y[i - 1]:
            xl = float(x[i - 1] + (half - y[i - 1]) / (y[i] - y[i - 1]) * (x[i] - x[i - 1]))
            break
    xr = float(x[-1])
    for i in range(imax, len(x) - 1):
        if y[i] >= half > y[i + 1]:
            xr = float(x[i] + (y[i] - half) / (y[i] - y[i + 1]) * (x[i + 1] - x[i]))
            break

    width = xr - xl
    return width if width > 0 else fallback


def _estimate(x: np.ndarray, y: np.ndarray) -> PeakFit:
    """numpy-only fallback: centroid-refined center + half-max-crossing width."""
    baseline = float(np.min(y))
    idx = int(np.argmax(y))
    peak = float(y[idx])
    center = float(x[idx])
    fwhm = _estimate_fwhm(x, y, center, baseline, peak)
    # Refine the center with a local intensity-weighted centroid within ~1 FWHM.
    mask = np.abs(x - center) <= max(fwhm, 1e-9)
    w = np.clip(y[mask] - baseline, 0.0, None)
    if w.sum() > 0:
        center = float(np.sum(x[mask] * w) / np.sum(w))
    ok = math.isfinite(center) and fwhm > 0
    return PeakFit(center, peak - baseline, fwhm, 0.5, baseline, ok, "estimate")


def fit_pseudo_voigt(x, y, err=None) -> PeakFit:
    """Fit a pseudo-Voigt + constant background to ``(x, y)``.

    Returns a :class:`PeakFit`. Falls back to a numpy estimate (``method=
    'estimate'``) when scipy is unavailable or the optimiser fails.
    """
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    finite = np.isfinite(x) & np.isfinite(y)
    x, y = x[finite], y[finite]
    if x.size < 3 or float(x.max() - x.min()) <= 0:
        return PeakFit(float("nan"), 0.0, 0.0, 0.5, 0.0, False, "estimate")

    order = np.argsort(x)
    x, y = x[order], y[order]
    if err is not None:
        err = np.asarray(err, dtype=float)[finite][order]

    guess = _estimate(x, y)
    try:
        from scipy.optimize import curve_fit, OptimizeWarning  # lazy: keep scipy optional
    except Exception:
        return guess

    def model(xx, height, center, fwhm, eta, bg):
        return pseudo_voigt(xx, height, center, fwhm, eta) + bg

    span = float(x.max() - x.min())
    p0 = [max(guess.height, 1e-9), guess.center, max(guess.fwhm, span / 100.0), 0.5, guess.background]
    bounds = (
        [0.0, float(x.min()), span / 1000.0, 0.0, -np.inf],
        [np.inf, float(x.max()), span, 1.0, np.inf],
    )
    sigma = None
    if err is not None and np.all(np.isfinite(err)) and np.all(err > 0):
        sigma = err
    try:
        # A singular/poorly-conditioned covariance is handled below (NaN errors),
        # so its OptimizeWarning is noise -- silence just that, just here.
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", OptimizeWarning)
            popt, pcov = curve_fit(
                model, x, y, p0=p0, bounds=bounds, sigma=sigma,
                absolute_sigma=sigma is not None, maxfev=8000,
            )
    except Exception:
        return guess

    height, center, fwhm, eta, bg = (float(v) for v in popt)
    if not (math.isfinite(center) and fwhm > 0 and math.isfinite(height)):
        return guess
    # 1-sigma standard errors from the covariance diagonal; NaN for any
    # non-finite/negative entry (a singular or poorly-conditioned covariance).
    with np.errstate(invalid="ignore"):
        diag = np.diag(np.asarray(pcov, dtype=float))
        perr = np.sqrt(np.where(np.isfinite(diag) & (diag >= 0.0), diag, np.nan))
    h_err, c_err, w_err, e_err, bg_err = (float(v) for v in perr)
    return PeakFit(
        center, height, fwhm, eta, bg, True, "pseudo_voigt",
        center_err=c_err, height_err=h_err, fwhm_err=w_err,
        eta_err=e_err, background_err=bg_err,
    )


def _robust_noise(y: np.ndarray) -> float:
    """MAD-based noise estimate (robust to the peaks themselves)."""
    med = float(np.median(y))
    return 1.4826 * float(np.median(np.abs(y - med)))


def peak_stands_out(intensities, height, *, min_dyn_frac: float = 0.1, min_snr: float = 4.0) -> bool:
    """Whether a fitted peak of amplitude ``height`` clears the profile noise.

    Rejects flat/noise regions: the peak amplitude must be a real fraction of the
    profile's dynamic range *and* stand above the robust (MAD) noise floor.
    """
    y = np.asarray(intensities, dtype=float)
    height = float(height)
    if height <= 0 or y.size == 0:
        return False
    dyn = float(np.max(y) - np.min(y))
    if dyn <= 0 or height < min_dyn_frac * dyn:
        return False
    noise = _robust_noise(y)
    return not (noise > 0 and height < min_snr * noise)


# The prominence gate never drops below the background level, estimated as
# median + BACKGROUND_MAD_K*MAD over the *non-zero* samples (diffraction
# backgrounds are exactly 0 for most samples, which collapses a plain MAD). This
# keeps iterative peeling from turning low background bumps into peaks once a
# dominant peak is flattened, while still admitting genuine faint peaks that a
# global-range-scaled floor would reject when one peak dwarfs the rest.
BACKGROUND_MAD_K = 6.0

# Candidates narrower than this (in samples, measured at half-max) are dropped as
# single-sample spikes rather than real peaks.
MIN_PEAK_WIDTH_SAMPLES = 1.5


def _background_floor(y) -> float:
    """Background level from the non-zero samples: ``median + K*MAD``.

    Ignores exact-zero samples so a sparse profile (mostly-zero baseline with a
    few peaks) yields the fluctuation level of the real 'grass', not 0.
    """
    pos = y[y > 1e-9]
    if pos.size < 3:
        return 0.0
    m = float(np.median(pos))
    mad = 1.4826 * float(np.median(np.abs(pos - m)))
    return m + BACKGROUND_MAD_K * mad


def find_profile_peaks(
    x,
    y,
    *,
    min_prominence_frac: float = 0.1,
    min_separation: float | None = None,
    max_peaks: int = 12,
    include_edges: bool = False,
    iterative: bool = True,
) -> list[int]:
    """Indices of peaks along a 1-D profile ``(x, y)``, sorted by position.

    A peak must rise a *prominence* of at least
    ``max(min_prominence_frac*dynamic_range, 4*MAD_noise, background_floor)`` above
    its surroundings (where ``background_floor`` is :func:`_background_floor`), be
    at least :data:`MIN_PEAK_WIDTH_SAMPLES` wide, and neighbouring peaks must be at
    least ``min_separation`` apart in ``x`` (defaults to ~1/50 of the span).
    ``scipy.signal.find_peaks`` is used when available; otherwise a numpy-only
    local-maxima + greedy NMS fallback is used.

    Both detectors only see *interior* local maxima, so a peak whose maximum sits
    at the first or last sample (the profile starts or ends already on top of a
    peak) is invisible to them. Set ``include_edges=True`` to also admit such
    boundary peaks: an end sample counts as a peak when it is above the same
    background floor the interior detectors use and does not rise into an
    interior neighbour.

    The relative part of the gate scales with the profile's dynamic range, so a
    tall peak inflates the range and hides shorter neighbours. With
    ``iterative=True`` (default), after the first pass each detected peak is
    flattened to its local baseline and detection re-runs on the residual, whose
    smaller dynamic range lowers the relative gate enough to reveal weaker peaks;
    the fixed ``background_floor`` keeps that residual gate from collapsing onto
    background. Set ``iterative=False`` for a single pass.
    """
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    finite = np.isfinite(x) & np.isfinite(y)
    x, y = x[finite], y[finite]
    if x.size < 3:
        return []
    order = np.argsort(x)
    x, y = x[order], y[order]

    dyn0 = float(np.max(y) - np.min(y))
    if dyn0 <= 0:
        return []
    span = float(x.max() - x.min())
    if min_separation is None:
        min_separation = span / 50.0 if span > 0 else 0.0

    # Background floor from the *original* profile. Every pass gates on at least
    # this, so peeling a dominant peak lowers the relative term (revealing genuine
    # subsidiary peaks) but never drops the gate onto background bumps.
    abs_floor = _background_floor(y)

    found = _detect_peaks_once(
        x, y, min_prominence_frac, min_separation, include_edges, abs_floor
    )

    if iterative and found:
        work = y.copy()
        for _ in range(max_peaks):
            # Flatten every already-found peak to its local baseline so the
            # residual's dynamic range shrinks and weaker peaks clear the gate.
            for i in found:
                lo, hi = _peak_span(work, int(i))
                work[lo : hi + 1] = min(float(work[lo]), float(work[hi]))
            if float(np.max(work) - np.min(work)) <= 0:
                break
            new = _detect_peaks_once(
                x, work, min_prominence_frac, min_separation, include_edges, abs_floor
            ) - found
            if not new:
                break
            found |= new

    idx = sorted(found)
    # Keep the strongest ``max_peaks`` but return them in positional order.
    if len(idx) > max_peaks:
        idx = sorted(sorted(idx, key=lambda i: y[i], reverse=True)[:max_peaks])
    return [int(i) for i in idx]


def _detect_peaks_once(
    x, y, min_prominence_frac, min_separation, include_edges, abs_floor: float = 0.0
) -> set[int]:
    """One detection pass over ``(x, y)``; returns a set of peak indices.

    ``abs_floor`` is a hard lower bound on the prominence gate (from the caller's
    original, un-peeled profile) so the gate cannot collapse on a flattened
    residual. Assumes ``x`` is sorted ascending and finite (caller guarantees).
    """
    dyn = float(np.max(y) - np.min(y))
    if dyn <= 0:
        return set()
    prominence = max(min_prominence_frac * dyn, 4.0 * _robust_noise(y), abs_floor)
    if prominence <= 0:
        prominence = 0.1 * dyn

    idx = _find_peaks_scipy(x, y, prominence, min_separation)
    if idx is None:
        idx = _find_peaks_numpy(x, y, prominence, min_separation)
    found = set(int(i) for i in idx)

    if include_edges:
        floor = float(np.median(y)) + prominence
        found |= set(_edge_peaks(x, y, floor, found, min_separation))
    return found


def _peak_span(y, i: int) -> tuple[int, int]:
    """Window around peak ``i`` bounded by the nearest local minima (or ends).

    Walks left/right while the profile is descending; stops at the first sample
    that starts rising again (a valley) or at the array boundary.
    """
    n = len(y)
    lo = i
    while lo > 0 and y[lo - 1] <= y[lo]:
        lo -= 1
    hi = i
    while hi < n - 1 and y[hi + 1] <= y[hi]:
        hi += 1
    return lo, hi


def _find_peaks_scipy(x, y, prominence, min_separation):
    """scipy.signal.find_peaks wrapper; returns None if scipy is unavailable."""
    try:
        from scipy.signal import find_peaks  # lazy: keep scipy optional
    except Exception:
        return None
    # ``distance`` is in samples; convert the x-separation using the median step.
    distance = None
    if min_separation and x.size > 1:
        dx = float(np.median(np.diff(x)))
        if dx > 0:
            distance = max(1, int(round(min_separation / dx)))
    # Gate on both prominence and an absolute height floor so pure noise (which
    # can still show prominent-looking excursions) does not register as peaks.
    # ``width`` (in samples, at half-max) drops lone single-sample spikes.
    floor = float(np.median(y)) + prominence
    peaks, _ = find_peaks(
        y, prominence=prominence, height=floor, distance=distance,
        width=MIN_PEAK_WIDTH_SAMPLES,
    )
    return list(peaks)


def _find_peaks_numpy(x, y, prominence, min_separation):
    """numpy-only fallback: strict local maxima above a floor, greedy NMS by height."""
    floor = float(np.median(y)) + prominence
    cand = [
        i
        for i in range(1, len(y) - 1)
        if y[i] > y[i - 1] and y[i] >= y[i + 1] and y[i] >= floor
    ]
    cand.sort(key=lambda i: y[i], reverse=True)
    kept: list[int] = []
    for i in cand:
        if all(abs(x[i] - x[j]) > min_separation for j in kept):
            kept.append(i)
    return sorted(kept)


def _edge_peaks(x, y, floor, existing, min_separation):
    """Boundary-sample peaks the interior detectors miss.

    An end sample is a peak when it clears ``floor`` (background gate) and does
    not rise into its neighbour, i.e. the profile is already on top of a peak at
    that boundary. Candidates within ``min_separation`` of an already-detected
    interior peak are dropped, since that peak already represents them.
    """
    edges: list[int] = []
    n = len(y)
    if n >= 2:
        if y[0] >= floor and y[0] >= y[1]:
            edges.append(0)
        if y[-1] >= floor and y[-1] >= y[-2]:
            edges.append(n - 1)
    return [
        e
        for e in edges
        if all(abs(x[e] - x[j]) > min_separation for j in existing)
    ]
