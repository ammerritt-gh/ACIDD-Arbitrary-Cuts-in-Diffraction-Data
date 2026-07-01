"""
Image reader module for .img files using fabio library.

This module provides functionality to open .img files and access both
internal (x, y) coordinates and external (H, K, L) coordinates for pixels,
as well as read pixel values.
"""

from typing import Optional, Tuple, Dict, Any, cast

import numpy as np

from .pixel_converter import (
    AffinePlaneConverter,
    PixelConverter,
    PixelConverterError,
    build_converter_for_img,
    get_default_converter,
)

try:
    import fabio
except ModuleNotFoundError as exc:
    raise ModuleNotFoundError(
        "The 'fabio' package is required to read .img files. Install it with "
        "'pip install -r requirements.txt' or 'pip install fabio'."
    ) from exc

# Note: tkinter is imported lazily inside the file-selection function to
# avoid requiring a GUI when the dialog is not used.


_USE_DEFAULT_CONVERTER = object()


class ImgReader:
    """
    Reader class for .img files using fabio library.
    
    This class provides methods to:
    - Open .img files
    - Access internal (x, y) pixel coordinates
    - Access external (H, K, L) coordinates
    - Read pixel values at specific coordinates
    """
    
    def __init__(
        self,
        filepath: Optional[str] = None,
        pixel_converter: Optional[PixelConverter] | object = _USE_DEFAULT_CONVERTER,
    ):
        """
        Initialize the ImgReader.
        
        Args:
            filepath: Optional path to an .img file to open immediately
            pixel_converter: Optional converter that provides pixel → HKL mappings.
                Pass None to disable the conversion and fall back to header heuristics.
        """
        self.filepath = None
        self.image = None
        self.data = None
        self.header = None
        # When the default sentinel is used, the converter is built from the opened
        # file's sibling geometry (.dcunwarp + .par) in open().  An explicit converter
        # (or None to disable) is respected as-is.
        self._auto_converter = pixel_converter is _USE_DEFAULT_CONVERTER
        if self._auto_converter:
            self.pixel_converter: Optional[PixelConverter] = None
        else:
            self.pixel_converter = cast(Optional[PixelConverter], pixel_converter)

        if filepath:
            self.open(filepath)
    
    def open(self, filepath: str) -> None:
        """
        Open a .img file using fabio.
        
        Args:
            filepath: Path to the .img file
            
        Raises:
            IOError: If the file cannot be opened
            ValueError: If the file format is not supported
        """
        try:
            self.image = fabio.open(filepath)
            self.data = self.image.data
            self.header = self.image.header
            self.filepath = filepath
        except Exception as e:
            raise IOError(f"Failed to open file {filepath}: {str(e)}")

        if self._auto_converter:
            self.pixel_converter = self._auto_build_converter()

    def _auto_build_converter(self) -> Optional[PixelConverter]:
        """Build a converter from the opened file's sibling geometry.

        Returns ``None`` (falling back to the header-based mapping) when the geometry
        files cannot be located or a converter cannot be built.
        """
        if self.data is None or not self.filepath:
            return None
        try:
            return build_converter_for_img(self.filepath, self.data.shape, data=self.data)
        except Exception:
            return None
    
    def get_data(self) -> np.ndarray:
        """
        Get the raw image data as a numpy array.
        
        Returns:
            numpy.ndarray: The image data
            
        Raises:
            RuntimeError: If no file is currently open
        """
        if self.data is None:
            raise RuntimeError("No file is currently open. Call open() first.")
        return self.data
    
    def get_shape(self) -> Tuple[int, int]:
        """
        Get the shape (dimensions) of the image.
        
        Returns:
            Tuple[int, int]: (height, width) of the image
            
        Raises:
            RuntimeError: If no file is currently open
        """
        if self.data is None:
            raise RuntimeError("No file is currently open. Call open() first.")
        return self.data.shape
    
    def get_pixel_value(self, x: int, y: int) -> float:
        """
        Get the pixel value at internal coordinates (x, y).
        
        Args:
            x: X coordinate (column index)
            y: Y coordinate (row index)
            
        Returns:
            float: The pixel value at (x, y)
            
        Raises:
            RuntimeError: If no file is currently open
            IndexError: If coordinates are out of bounds
        """
        if self.data is None:
            raise RuntimeError("No file is currently open. Call open() first.")
        
        try:
            return float(self.data[y, x])
        except IndexError:
            raise IndexError(f"Coordinates ({x}, {y}) are out of bounds for image of shape {self.data.shape}")
    
    def get_internal_coordinates(self, x: int, y: int) -> Dict[str, int]:
        """
        Get the internal (x, y) coordinates for a pixel.
        
        This method validates and returns the internal pixel coordinates.
        
        Args:
            x: X coordinate (column index)
            y: Y coordinate (row index)
            
        Returns:
            Dict[str, int]: Dictionary with 'x' and 'y' keys
            
        Raises:
            RuntimeError: If no file is currently open
            IndexError: If coordinates are out of bounds
        """
        if self.data is None:
            raise RuntimeError("No file is currently open. Call open() first.")
        
        height, width = self.data.shape
        if not (0 <= x < width and 0 <= y < height):
            raise IndexError(f"Coordinates ({x}, {y}) are out of bounds for image of shape {self.data.shape}")
        
        return {'x': x, 'y': y}
    
    def get_external_coordinates(self, x: int, y: int) -> Dict[str, float]:
        """
        Get the external (H, K, L) coordinates for a pixel.
        
        This method attempts to compute reciprocal space coordinates (H, K, L)
        based on the image header metadata. The exact transformation depends on
        the experimental setup and may require calibration parameters.
        
        For now, this provides a basic transformation. Users should customize
        this based on their specific experimental setup.
        
        Args:
            x: X coordinate (column index)
            y: Y coordinate (row index)
            
        Returns:
            Dict[str, float]: Dictionary with 'H', 'K', and 'L' keys
            
        Raises:
            RuntimeError: If no file is currently open
            IndexError: If coordinates are out of bounds
        """
        if self.data is None:
            raise RuntimeError("No file is currently open. Call open() first.")
        
        # Validate coordinates
        height, width = self.data.shape
        if not (0 <= x < width and 0 <= y < height):
            raise IndexError(f"Coordinates ({x}, {y}) are out of bounds for image of shape {self.data.shape}")
        
        # Prefer calibrated converter if available, otherwise fall back to
        # the basic header-derived mapping used previously.
        if self.pixel_converter is not None:
            try:
                h, k, l = self.pixel_converter.pixel_to_hkl(x, y)
                return {'H': float(h), 'K': float(k), 'L': float(l)}
            except PixelConverterError:
                pass
            except Exception:
                pass

        # Try to extract coordinate transformation parameters from header
        # This is a basic implementation - actual transformation depends on
        # the specific instrument and experimental setup

        # Default simple mapping (can be customized based on header info)
        h = float(x)
        k = float(y)
        l = 0.0
        
        # Check if header contains coordinate transformation info
        if self.header:
            # Look for common header keys that might contain coordinate info
            # These are examples and may need to be adjusted based on actual header format
            if 'H_START' in self.header and 'H_STEP' in self.header:
                h = float(self.header['H_START']) + x * float(self.header['H_STEP'])
            if 'K_START' in self.header and 'K_STEP' in self.header:
                k = float(self.header['K_START']) + y * float(self.header['K_STEP'])
            if 'L_START' in self.header:
                l = float(self.header['L_START'])
            elif 'L_VALUE' in self.header:
                l = float(self.header['L_VALUE'])
        
        return {'H': h, 'K': k, 'L': l}
    
    def get_pixel_info(self, x: int, y: int) -> Dict[str, Any]:
        """
        Get complete information about a pixel including internal coordinates,
        external coordinates, and pixel value.
        
        Args:
            x: X coordinate (column index)
            y: Y coordinate (row index)
            
        Returns:
            Dict[str, Any]: Dictionary containing:
                - 'internal': Internal (x, y) coordinates
                - 'external': External (H, K, L) coordinates
                - 'value': Pixel value
            
        Raises:
            RuntimeError: If no file is currently open
            IndexError: If coordinates are out of bounds
        """
        return {
            'internal': self.get_internal_coordinates(x, y),
            'external': self.get_external_coordinates(x, y),
            'value': self.get_pixel_value(x, y)
        }
    
    def get_slice_geometry(self) -> Optional[AffinePlaneConverter]:
        """Return the affine reciprocal-layer geometry for the open file, if any.

        Provides the derived-geometry helpers (pixel sizes in HKL, HKL<->pixel,
        axis labels, longitudinal/transverse directions).  Returns ``None`` for
        legacy/goniometer converters or when no converter could be built, so HKL
        features degrade gracefully to the pixel-only path.
        """
        if isinstance(self.pixel_converter, AffinePlaneConverter):
            return self.pixel_converter
        return None

    def get_header(self) -> Dict:
        """
        Get the image header metadata.
        
        Returns:
            Dict: The image header containing metadata
            
        Raises:
            RuntimeError: If no file is currently open
        """
        if self.image is None:
            raise RuntimeError("No file is currently open. Call open() first.")
        return self.header if self.header else {}
    
    def close(self) -> None:
        """
        Close the currently open image and free resources.
        """
        self.image = None
        self.data = None
        self.header = None
        self.filepath = None
    
    def __enter__(self):
        """Context manager entry."""
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.close()
        return False
    
    def __repr__(self) -> str:
        """String representation of the ImgReader."""
        if self.filepath:
            shape = self.data.shape if self.data is not None else "unknown"
            return f"ImgReader(filepath='{self.filepath}', shape={shape})"
        return "ImgReader(no file open)"

def select_file_dialog(initialdir: Optional[str] = None) -> Optional[str]:
    """
    Open a file-selection dialog and return the chosen filepath.

    Args:
        initialdir: Optional initial directory for the dialog.

    Returns:
        The selected filepath as a string, or `None` if the dialog was
        cancelled.
    """
    try:
        import tkinter as tk
        from tkinter import filedialog
    except Exception:
        # If tkinter is not available (headless environment), return None
        return None

    root = tk.Tk()
    root.withdraw()
    try:
        filepath = filedialog.askopenfilename(
            title="Select .img file",
            initialdir=initialdir or "",
            filetypes=[("IMG files", "*.img"), ("All files", "*")]
        )
    finally:
        try:
            root.destroy()
        except Exception:
            pass

    return filepath or None


@classmethod
def from_file_dialog(cls, initialdir: Optional[str] = None) -> Optional['ImgReader']:
    """
    Convenience constructor that opens a file-selection dialog, then loads
    and returns an `ImgReader` for the selected file.

    Args:
        initialdir: Optional initial directory for the dialog.

    Returns:
        An `ImgReader` instance if a file was selected and opened successfully,
        otherwise `None`.
    """
    filepath = select_file_dialog(initialdir=initialdir)
    if not filepath:
        return None
    reader = cls()
    reader.open(filepath)
    return reader

# Attach the convenience constructor to the class so it can be used as
# `ImgReader.from_file_dialog(...)` without changing other code.
setattr(ImgReader, "from_file_dialog", from_file_dialog)
