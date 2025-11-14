"""
Arby-Cut: Make arbitrary cuts in xy slices with binning.

This package provides tools for working with .img files using the fabio library,
allowing users to view external and internal coordinates and read pixel values.
"""

from .img_reader import ImgReader

__version__ = "0.1.0"
__all__ = ["ImgReader"]
