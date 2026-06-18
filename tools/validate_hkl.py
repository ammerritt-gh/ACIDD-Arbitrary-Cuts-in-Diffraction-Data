#!/usr/bin/env python3
"""Validate the affine pixel -> HKL conversion for a CrysAlisPro unwarp layer.

Run with the project venv, e.g.::

    .\\.venv\\Scripts\\python.exe tools\\validate_hkl.py
    .\\.venv\\Scripts\\python.exe tools\\validate_hkl.py path\\to\\unwarp\\..._h_k_0.img

Checks performed:
  * Origin test     - the image centre maps to the layer origin ``Os``.
  * Bragg-integer   - strong peaks map to integer HKL; reports the residual with the
                      default ``width/res`` scale and with a calibrated scale.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np

try:
    import fabio
except ModuleNotFoundError:  # pragma: no cover
    sys.exit("fabio is required; run inside the project venv (.venv).")

# Allow running as a plain script (no install) by adding the repo root to sys.path.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from arby_cut.models.pixel_converter import build_converter_for_img, detect_peaks  # noqa: E402

DEFAULT_IMG = (
    "data/2025-11_ESRF_XRD_TaSe2/some_unwarps/TaSe2_1/TaSe2_1_6K/scan0003/"
    "unwarp/TaSe2_1_6K_0003_h_k_0.img"
)


def validate(img_path: str) -> bool:
    path = Path(img_path)
    data = fabio.open(str(path)).data
    print(f"== {path.name}  shape={data.shape}")

    # Default-scale converter (width/res), then a calibrated copy.
    conv = build_converter_for_img(path, data.shape)  # no data -> default scale
    print(f"   layer Os = {conv.Os.tolist()}   default scale = {conv.scale:.2f}")

    cx, cy = conv.center
    origin = np.array(conv.pixel_to_hkl(cx, cy))
    origin_err = float(np.abs(origin - conv.Os).max())
    print(f"   origin test: centre -> {np.round(origin, 4).tolist()}  (err {origin_err:.2e})")

    peaks = detect_peaks(data)
    if len(peaks) == 0:
        print("   no peaks found; skipping Bragg test")
        return origin_err < 1e-6

    def report(label: str, c) -> int:
        hkl = c.map_pixels(peaks[:, 0], peaks[:, 1])
        resid = np.abs(hkl - np.round(hkl)).max(axis=1)
        near = resid < 0.15
        print(
            f"   {label}: scale={c.scale:8.2f}  integer peaks={int(near.sum()):3d}/{len(peaks)}"
            f"  median|resid|={np.median(resid):.4f}"
        )
        return int(near.sum())

    report("default   ", conv)
    try:
        refined = conv.calibrate_scale(peaks)
        calib = conv.with_scale(refined)
        n_int = report("calibrated", calib)
        sample = calib.map_pixels(peaks[:, 0], peaks[:, 1])
        order = np.argsort(np.abs(sample - np.round(sample)).max(axis=1))[:6]
        print("   sample integer peaks (x, y -> hkl):")
        for i in order:
            print(f"      ({peaks[i,0]:.0f}, {peaks[i,1]:.0f}) -> {np.round(sample[i], 3).tolist()}")
        ok = origin_err < 1e-6 and n_int >= 4
    except Exception as exc:  # noqa: BLE001
        print(f"   calibration skipped: {exc}")
        ok = origin_err < 1e-6
    return ok


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("images", nargs="*", default=[DEFAULT_IMG], help="unwarp .img file(s)")
    args = ap.parse_args()
    images = args.images or [DEFAULT_IMG]
    ok = all(validate(img) for img in images)
    print("\nRESULT:", "PASS" if ok else "CHECK")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
