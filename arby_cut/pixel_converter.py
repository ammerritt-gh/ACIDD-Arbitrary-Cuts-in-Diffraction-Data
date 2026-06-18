"""Compatibility shim: expose model symbols under ``arby_cut.pixel_converter``.

This module forwards imports to ``arby_cut.models.pixel_converter`` so existing
imports continue to work while the real implementation lives under
``arby_cut.models``.
"""

from .models.pixel_converter import *  # noqa: F401,F403

__all__ = [
    "AffinePlaneConverter",
    "DetectorGeometry",
    "GoniometerConverter",
    "PixelConverter",
    "PixelConverterError",
    "build_converter_for_img",
    "detect_peaks",
    "get_default_converter",
]
