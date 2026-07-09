"""Cut templates: capture a set of cuts and re-apply them to other images.

A *template cut* stores a cut in a calibration-independent form so it can be
re-projected onto a different image (a different temperature, or an adjacent
reciprocal-space slice such as HK2 -> HK3). Endpoints are kept as reciprocal
(H, K, L) triples; bin/step are kept in r.l.u. Raw source pixels are kept as a
fallback for uncalibrated images (only meaningful on a shared pixel grid).

These are pure functions (no Qt) so the geometry logic is unit-testable. The
``geom`` argument is the slice geometry returned by ``ViewModel.get_slice_geometry()``
(an ``AffinePlaneConverter`` or ``None`` when the image has no HKL calibration).
"""

from __future__ import annotations

import math
from typing import Any, Optional

_FIX_KEYS = (
    "fix_horizontal",
    "fix_vertical",
    "fix_longitudinal",
    "fix_transverse",
    "fix_u",
    "fix_v",
)


def _unit_and_perp(x1: float, y1: float, x2: float, y2: float):
    """Return unit vectors ``(ux, uy)`` along the cut and ``(px, py)`` perpendicular.

    Returns ``None`` if the endpoints are coincident (no defined direction).
    """
    dx, dy = x2 - x1, y2 - y1
    length = math.hypot(dx, dy)
    if length < 1e-9:
        return None
    ux, uy = dx / length, dy / length
    return (ux, uy), (-uy, ux)


def capture_template(cut_dicts: list[dict], geom: Any) -> list[dict]:
    """Normalize live ``cut_data`` dicts into portable template-cut dicts.

    When ``geom`` is available, endpoints are recorded in HKL and bin/step in
    r.l.u.; raw source pixels are always kept as a fallback.
    """
    template: list[dict] = []
    for cut in cut_dicts:
        x1 = float(cut.get("x1", 0.0))
        y1 = float(cut.get("y1", 0.0))
        x2 = float(cut.get("x2", 0.0))
        y2 = float(cut.get("y2", 0.0))
        units = cut.get("units", "pixels")
        bin_val = float(cut.get("bin_size", 0.0))
        step_val = float(cut.get("step_size", 0.0))

        start_hkl: Optional[list[float]] = None
        end_hkl: Optional[list[float]] = None
        bin_rlu: Optional[float] = None
        step_rlu: Optional[float] = None
        bin_px = bin_val
        step_px = step_val

        if geom is not None:
            start_hkl = [float(v) for v in geom.pixel_to_hkl(x1, y1)]
            end_hkl = [float(v) for v in geom.pixel_to_hkl(x2, y2)]
            dirs = _unit_and_perp(x1, y1, x2, y2)
            if dirs is not None:
                (ux, uy), (perp_x, perp_y) = dirs
                rlu_par = geom.rlu_per_pixel_along(ux, uy)
                rlu_perp = geom.rlu_per_pixel_along(perp_x, perp_y)
                if units == "hkl":
                    # Already r.l.u.; derive the pixel fallback for uncalibrated targets.
                    bin_rlu, step_rlu = bin_val, step_val
                    bin_px = bin_val / rlu_perp if rlu_perp > 0 else bin_val
                    step_px = step_val / rlu_par if rlu_par > 0 else step_val
                else:
                    # Pixel-native; derive r.l.u. so the physical width carries over.
                    bin_px, step_px = bin_val, step_val
                    bin_rlu = bin_val * rlu_perp if rlu_perp > 0 else None
                    step_rlu = step_val * rlu_par if rlu_par > 0 else None

        entry = {
            "start_hkl": start_hkl,
            "end_hkl": end_hkl,
            "x1": x1, "y1": y1, "x2": x2, "y2": y2,
            "bin_rlu": bin_rlu, "step_rlu": step_rlu,
            "bin_px": bin_px, "step_px": step_px,
            "color": cut.get("color"),
        }
        for key in _FIX_KEYS:
            entry[key] = bool(cut.get(key, False))
        template.append(entry)
    return template


def _target_pixel(hkl: list[float], geom: Any) -> tuple[float, float, float]:
    """Map an HKL triple to target pixels, preserving in-plane coordinates.

    The slice's fixed Miller index is replaced with the *target* slice's value so
    a template from e.g. the HK2 layer lands on the same (H, K) in the HK3 layer.
    ``out_of_plane`` (1/A) reports how far the point sits off the target plane.
    """
    fi = geom.fixed_index()
    t = list(hkl)
    if fi is not None:
        t[fi] = float(geom.Os[fi])
    x, y, oop = geom.hkl_to_pixel(t)
    return float(x), float(y), float(oop)


def apply_template(template_cuts: list[dict], geom: Any) -> tuple[list[dict], float, int]:
    """Build ``cut_data`` dicts for the target image from a template.

    Returns ``(cut_data_list, max_out_of_plane, n_pixel_fallback)``.
    ``max_out_of_plane`` (1/A) is the worst off-plane distance of any HKL-mapped
    endpoint; ``n_pixel_fallback`` counts cuts that could not use HKL (uncalibrated
    target or template cut without HKL) and were placed by raw pixel copy.
    """
    cut_data_list: list[dict] = []
    max_oop = 0.0
    n_pixel_fallback = 0

    for tc in template_cuts:
        has_hkl = (
            geom is not None
            and tc.get("start_hkl") is not None
            and tc.get("end_hkl") is not None
        )
        if has_hkl:
            x1, y1, oop1 = _target_pixel(tc["start_hkl"], geom)
            x2, y2, oop2 = _target_pixel(tc["end_hkl"], geom)
            max_oop = max(max_oop, oop1, oop2)
            if tc.get("bin_rlu") is not None and tc.get("step_rlu") is not None:
                units, bin_size, step_size = "hkl", tc["bin_rlu"], tc["step_rlu"]
            else:
                units, bin_size, step_size = "pixels", tc.get("bin_px", 0.0), tc.get("step_px", 0.0)
        else:
            n_pixel_fallback += 1
            x1, y1 = tc.get("x1", 0.0), tc.get("y1", 0.0)
            x2, y2 = tc.get("x2", 0.0), tc.get("y2", 0.0)
            units, bin_size, step_size = "pixels", tc.get("bin_px", 0.0), tc.get("step_px", 0.0)

        cut_data = {
            "x1": float(x1), "y1": float(y1), "x2": float(x2), "y2": float(y2),
            "bin_size": float(bin_size), "step_size": float(step_size),
            "units": units,
            "color": tc.get("color"),
        }
        for key in _FIX_KEYS:
            cut_data[key] = bool(tc.get(key, False))
        cut_data_list.append(cut_data)

    return cut_data_list, max_oop, n_pixel_fallback
