"""Arby-Cut package.

Top-level convenience exports for the package. Domain-specific model code lives
under the `arby_cut.models` package.
"""

from .img_reader import ImgReader

__version__ = "0.1.0"
__all__ = ["ImgReader"]

