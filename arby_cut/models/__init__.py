"""Model utilities for Arby-Cut.

This package contains domain model code (e.g., pixel conversion).
"""

from .pixel_converter import DetectorGeometry, PixelConverter, PixelConverterError, get_default_converter

__all__ = [
    "DetectorGeometry",
    "PixelConverter",
    "PixelConverterError",
    "get_default_converter",
]
