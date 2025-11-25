"""Arby-Cut package.

Top-level convenience exports for the package. Domain-specific model code lives
under the `arby_cut.models` package.
"""

from .img_reader import ImgReader
from .cracker_parser import CrackerData, parse_cracker_file, parse_img_header_angles
from .pixel_converter import (
    PixelConverter,
    DetectorGeometry,
    create_converter_from_cracker,
    set_default_converter,
    get_default_converter,
)

__version__ = "0.1.0"
__all__ = [
    "ImgReader",
    "CrackerData",
    "parse_cracker_file",
    "parse_img_header_angles",
    "PixelConverter",
    "DetectorGeometry",
    "create_converter_from_cracker",
    "set_default_converter",
    "get_default_converter",
]
