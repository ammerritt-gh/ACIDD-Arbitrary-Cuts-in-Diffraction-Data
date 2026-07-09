"""ACIDD package.

Top-level convenience exports for the package. Domain-specific model code lives
under the `acidd.models` package.
"""

from .img_reader import ImgReader

__version__ = "1.0.0"
__all__ = ["ImgReader"]

