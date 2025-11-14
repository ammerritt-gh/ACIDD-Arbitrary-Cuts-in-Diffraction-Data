"""Utilities for converting detector pixel positions into HKL coordinates."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Tuple

import numpy as np

__all__ = [
    "DetectorGeometry",
    "PixelConverter",
    "PixelConverterError",
    "get_default_converter",
]


@dataclass(frozen=True)
class DetectorGeometry:
    """Container for detector and beamline parameters."""

    pixel_size_mm: float
    x_beam_pixels: float
    y_beam_pixels: float
    detector_distance_mm: float
    wavelength_angstrom: float
    UB_matrix: np.ndarray


class PixelConverterError(RuntimeError):
    """Raised when a pixel cannot be converted into a reciprocal-space vector."""


class PixelConverter:
    """Convert detector pixel coordinates into scattering vectors and HKL."""

    def __init__(self, geometry: DetectorGeometry) -> None:
        self.geometry = geometry
        self._ub_inv = np.linalg.inv(geometry.UB_matrix)

    def _pixel_direction(self, i: float, j: float) -> np.ndarray:
        g = self.geometry
        x_mm = (i - g.x_beam_pixels) * g.pixel_size_mm
        y_mm = (j - g.y_beam_pixels) * g.pixel_size_mm
        z_mm = g.detector_distance_mm
        return np.array([x_mm, y_mm, z_mm], dtype=np.float64)

    def pixel_to_q(self, i: float, j: float) -> np.ndarray:
        """Return the scattering vector Q for the provided pixel."""

        direction = self._pixel_direction(i, j)
        norm = np.linalg.norm(direction)
        if norm == 0.0:
            raise PixelConverterError("Detector direction vector has zero length.")

        wavelength = self.geometry.wavelength_angstrom
        k_f = direction / (wavelength * norm)
        k_i = np.array([0.0, 0.0, 1.0 / wavelength], dtype=np.float64)
        return k_f - k_i

    def pixel_to_hkl(self, i: float, j: float) -> Tuple[float, float, float]:
        """Return the (H, K, L) coordinates for a detector pixel."""

        q_vec = self.pixel_to_q(i, j)
        hkl = self._ub_inv @ q_vec
        return float(hkl[0]), float(hkl[1]), float(hkl[2])

    def grid_to_hkl(self, width: int, height: int) -> np.ndarray:
        """Vectorized conversion for an entire detector plane."""

        xs = (np.arange(width, dtype=np.float64) - self.geometry.x_beam_pixels) * self.geometry.pixel_size_mm
        ys = (np.arange(height, dtype=np.float64) - self.geometry.y_beam_pixels) * self.geometry.pixel_size_mm
        x_grid, y_grid = np.meshgrid(xs, ys)
        z_grid = np.full_like(x_grid, self.geometry.detector_distance_mm)
        direction = np.stack([x_grid, y_grid, z_grid], axis=-1)
        norms = np.linalg.norm(direction, axis=-1, keepdims=True)
        if np.any(norms == 0):
            raise PixelConverterError("Encountered zero-length direction vector when converting grid.")

        wavelength = self.geometry.wavelength_angstrom
        k_f = direction / (wavelength * norms)
        k_i = np.array([0.0, 0.0, 1.0 / wavelength], dtype=np.float64)
        q = k_f - k_i
        # Multiply each Q by UB_inv
        hkl = q @ self._ub_inv.T
        return hkl


_DEFAULT_CONVERTER: PixelConverter | None = None


def get_default_converter() -> PixelConverter:
    """Return a lazily created converter using the calibrated beamline geometry."""

    global _DEFAULT_CONVERTER
    if _DEFAULT_CONVERTER is None:
        geometry = DetectorGeometry(
            pixel_size_mm=0.075,
            x_beam_pixels=1633.96272,
            y_beam_pixels=1678.64114,
            detector_distance_mm=159.941,
            wavelength_angstrom=0.4098,
            UB_matrix=np.array(
                [
                    [6.42657704760e-03, 8.93240015668e-03, 3.25266817425e-02],
                    [1.28800759555e-01, 1.06548481504e-01, -1.99400014902e-03],
                    [-4.89829475323e-02, 8.71622446167e-02, -8.91877878825e-04],
                ],
                dtype=np.float64,
            ),
        )
        _DEFAULT_CONVERTER = PixelConverter(geometry)
    return _DEFAULT_CONVERTER


def _demo() -> None:
    converter = get_default_converter()
    i_pixel, j_pixel = 1700, 1600
    hkl = converter.pixel_to_hkl(i_pixel, j_pixel)
    print(f"Pixel ({i_pixel}, {j_pixel}) -> HKL: {hkl}")


if __name__ == "__main__":
    _demo()
