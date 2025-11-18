from __future__ import annotations

import numpy as np
from typing import Any, Dict, Optional, Tuple, List

from .img_reader import ImgReader


class ImgReaderModel:
    """Thin wrapper around the low-level ImgReader to expose a stable API."""

    def __init__(self) -> None:
        self.reader: Optional[ImgReader] = None

    def open(self, filepath: str) -> None:
        if self.reader:
            self.close()
        self.reader = ImgReader(filepath)

    def close(self) -> None:
        if self.reader:
            try:
                self.reader.close()
            finally:
                self.reader = None

    def is_open(self) -> bool:
        return self.reader is not None

    def get_data(self) -> np.ndarray:
        if not self.reader:
            raise RuntimeError("Reader not opened")
        return self.reader.get_data()

    def get_header(self) -> Dict[str, Any]:
        if not self.reader:
            return {}
        return self.reader.get_header() or {}

    def get_pixel_value(self, x: int, y: int) -> float:
        if not self.reader:
            raise RuntimeError("Reader not opened")
        return float(self.reader.get_pixel_value(x, y))

    def get_external_coordinates(self, x: int, y: int) -> Dict[str, float]:
        if not self.reader:
            return {"H": 0.0, "K": 0.0, "L": 0.0}
        return self.reader.get_external_coordinates(x, y) or {}


class ImgReaderViewModel:
    """ViewModel holding presentation state and operations for ImgReader.

    This object is UI-framework independent: the view pulls data and state
    from the ViewModel and pushes user actions back to it.
    """

    INTENSITY_MAX_VALUE = 10.0
    BOX_SAMPLES = 5  # sub-pixel samples per dimension when estimating coverage
    MAX_VECTOR_SAMPLES = 2_000_000  # cap for vectorized sampling points per box

    def __init__(self) -> None:
        self.model = ImgReaderModel()

        # Presentation state
        self.data_min: Optional[float] = None
        self.data_max: Optional[float] = None
        self.low_value: float = 0.0
        self.high_value: float = 1.0
        self.intensity_mode: str = "linear"
        self.zoom_factor: float = 1.0
        self.image_size: Tuple[int, int] = (0, 0)  # (width, height)

    def load_file(self, filepath: str) -> None:
        self.model.open(filepath)
        data = self.get_data()
        height, width = data.shape
        self.image_size = (width, height)
        self.configure_intensity_controls(data)

    def close(self) -> None:
        self.model.close()

    def get_data(self) -> np.ndarray:
        return self.model.get_data()

    def get_header(self) -> Dict[str, Any]:
        return self.model.get_header()

    def get_pixel_info(self, x: int, y: int) -> Tuple[float, Dict[str, float]]:
        val = self.model.get_pixel_value(x, y)
        coords = self.model.get_external_coordinates(x, y)
        return val, coords

    def configure_intensity_controls(self, data: np.ndarray) -> None:
        finite_mask = np.isfinite(data)
        finite_data = data[finite_mask]
        if finite_data.size == 0:
            data_min = 0.0
            data_max = 1.0
            auto_low = 0.0
            auto_high = 1.0
        else:
            data_min = float(finite_data.min())
            data_max = float(finite_data.max())
            if data_min == data_max:
                data_max = data_min + 1.0
            auto_low = data_min
            auto_high = min(data_max, self.INTENSITY_MAX_VALUE)

        auto_low = max(data_min, min(auto_low, data_max - 1e-6))
        auto_high = max(auto_low + 1e-6, min(auto_high, data_max))

        self.data_min = data_min
        self.data_max = data_max
        self.low_value = auto_low
        self.high_value = auto_high

    def set_low_high(self, low: float, high: float) -> None:
        if self.data_min is None or self.data_max is None:
            return
        low = max(self.data_min, min(low, self.data_max))
        high = max(self.data_min, min(high, self.data_max))
        if low >= high:
            # enforce a tiny separation
            if low == self.data_min:
                high = low + 1e-6
            else:
                low = high - 1e-6
        self.low_value = low
        self.high_value = high

    def set_intensity_mode(self, mode: str) -> None:
        if mode not in ("linear", "log"):
            raise ValueError("mode must be 'linear' or 'log'")
        self.intensity_mode = mode

    def zoom_in(self) -> None:
        self.zoom_factor *= 1.2

    def zoom_out(self) -> None:
        self.zoom_factor /= 1.2
        if self.zoom_factor < 0.1:
            self.zoom_factor = 0.1

    def zoom_reset(self) -> None:
        self.zoom_factor = 1.0

    @staticmethod
    def _normalize_image(
        data: np.ndarray,
        low_value: float,
        high_value: float,
        mode: str,
    ) -> Tuple[np.ndarray, float, float]:
        finite_mask = np.isfinite(data)
        if not finite_mask.any():
            return np.zeros_like(data, dtype=np.uint8), 0.0, 0.0

        finite_data = data[finite_mask].astype(np.float64, copy=False)
        data_min = float(finite_data.min())
        data_max = float(finite_data.max())
        clamped_low = max(data_min, min(low_value, data_max))
        clamped_high = max(clamped_low + 1e-6, min(high_value, data_max))

        if clamped_high == clamped_low:
            normalized = np.zeros_like(data, dtype=np.float32)
        else:
            normalized = (data - clamped_low) / (clamped_high - clamped_low)

        normalized = np.clip(normalized, 0.0, 1.0)
        if mode == "log":
            normalized = np.log10(1.0 + 9.0 * normalized) / np.log10(10.0)
        normalized[~finite_mask] = 0.0
        return (normalized * 255).astype(np.uint8), clamped_low, clamped_high

    def get_normalized_image(self) -> Tuple[np.ndarray, float, float]:
        data = self.get_data()
        return self._normalize_image(data, self.low_value, self.high_value, self.intensity_mode)

    def get_stats(self) -> Dict[str, float]:
        data = self.get_data()
        height, width = data.shape
        return {
            "min": float(data.min()),
            "max": float(data.max()),
            "mean": float(data.mean()),
            "center": float(data[height // 2, width // 2]),
        }

    def compute_cut(
        self,
        x1: float,
        y1: float,
        x2: float,
        y2: float,
        bin_size: float,
        step_size: float
    ) -> Tuple[np.ndarray, np.ndarray]:
        """
        Compute an arbitrary cut through the image data.

        Args:
            x1, y1: Coordinates of the first marker
            x2, y2: Coordinates of the second marker
            bin_size: Width of integration box perpendicular to the cut line
            step_size: Distance between integration boxes along the cut line

        Returns:
            Tuple of (bin_numbers, integrated_intensities)
        """
        data = self.get_data()
        height, width = data.shape

        # Calculate line parameters
        dx = x2 - x1
        dy = y2 - y1
        line_length = np.sqrt(dx**2 + dy**2)

        if line_length < 1e-6:
            return np.array([]), np.array([])

        # Unit vector along the line
        ux = dx / line_length
        uy = dy / line_length

        # Unit vector perpendicular to the line
        px = -uy
        py = ux

        # Number of bins along the line
        num_bins = max(1, int(np.ceil(line_length / step_size)))

        bin_numbers = []
        intensities = []

        # For each bin along the line
        for bin_idx in range(num_bins):
            # Center of this bin along the line
            t = (bin_idx + 0.5) * step_size
            if t > line_length:
                break

            center_x = x1 + t * ux
            center_y = y1 + t * uy

            # Integrate over the bin area
            integrated_intensity = self._integrate_box(
                data, width, height,
                center_x, center_y,
                ux, uy, px, py,
                step_size, bin_size
            )

            bin_numbers.append(bin_idx)
            intensities.append(integrated_intensity)

        return np.array(bin_numbers), np.array(intensities)

    def _integrate_box(
        self,
        data: np.ndarray,
        width: int,
        height: int,
        center_x: float,
        center_y: float,
        ux: float,
        uy: float,
        px: float,
        py: float,
        length: float,
        width_perp: float
    ) -> float:
        """
        Integrate pixel values over a rectangular box with partial pixel coverage.

        Args:
            data: Image data array
            width, height: Image dimensions
            center_x, center_y: Center of the integration box
            ux, uy: Unit vector along the cut line
            px, py: Unit vector perpendicular to the cut line
            length: Length of the box parallel to the cut line
            width_perp: Width of the box perpendicular to the cut line

        Returns:
            Integrated intensity value
        """
        # Define the four corners of the integration box
        half_length = length / 2.0
        half_width = width_perp / 2.0

        corners = [
            (center_x - half_length * ux - half_width * px,
             center_y - half_length * uy - half_width * py),
            (center_x + half_length * ux - half_width * px,
             center_y + half_length * uy - half_width * py),
            (center_x + half_length * ux + half_width * px,
             center_y + half_length * uy + half_width * py),
            (center_x - half_length * ux + half_width * px,
             center_y - half_length * uy + half_width * py),
        ]

        # Find bounding box in pixel coordinates
        xs = [c[0] for c in corners]
        ys = [c[1] for c in corners]
        min_x = max(0, int(np.floor(min(xs))))
        max_x = min(width - 1, int(np.ceil(max(xs))))
        min_y = max(0, int(np.floor(min(ys))))
        max_y = min(height - 1, int(np.ceil(max(ys))))

        width_span = max_x - min_x + 1
        height_span = max_y - min_y + 1
        total_samples = width_span * height_span * (self.BOX_SAMPLES ** 2)

        if total_samples <= self.MAX_VECTOR_SAMPLES:
            return self._integrate_box_vectorized(
                data,
                width,
                height,
                corners,
                min_x,
                min_y,
                width_span,
                height_span,
            )

        return self._integrate_box_fallback(
            data, min_x, max_x, min_y, max_y, corners
        )

    def _integrate_box_vectorized(
        self,
        data: np.ndarray,
        width: int,
        height: int,
        corners: List[Tuple[float, float]],
        min_x: int,
        min_y: int,
        width_span: int,
        height_span: int,
    ) -> float:
        """Integrate using a vectorized sub-pixel sampling grid."""
        samples = self.BOX_SAMPLES
        sub_span_x = width_span * samples
        sub_span_y = height_span * samples

        # Sub-pixel centers across the bounding box
        sub_x = (np.arange(sub_span_x, dtype=np.float64) + 0.5) / samples + min_x
        sub_y = (np.arange(sub_span_y, dtype=np.float64) + 0.5) / samples + min_y
        sample_xs, sample_ys = np.meshgrid(sub_x, sub_y)

        inside_mask = self._points_in_polygon_array(sample_xs, sample_ys, corners)
        if not inside_mask.any():
            return 0.0

        pixel_x = np.clip(np.floor(sample_xs).astype(np.int64), 0, width - 1)
        pixel_y = np.clip(np.floor(sample_ys).astype(np.int64), 0, height - 1)

        pixel_values = data[pixel_y, pixel_x]
        return float(pixel_values[inside_mask].sum() / (samples ** 2))

    def _integrate_box_fallback(
        self,
        data: np.ndarray,
        min_x: int,
        max_x: int,
        min_y: int,
        max_y: int,
        corners: List[Tuple[float, float]],
    ) -> float:
        """Fallback integration using per-pixel coverage calculations."""
        total_intensity = 0.0
        for py_idx in range(min_y, max_y + 1):
            for px_idx in range(min_x, max_x + 1):
                coverage = self._calculate_pixel_coverage(px_idx, py_idx, corners)
                if coverage <= 0:
                    continue
                total_intensity += data[py_idx, px_idx] * coverage
        return total_intensity

    def _calculate_pixel_coverage(
        self,
        px: int,
        py: int,
        box_corners: List[Tuple[float, float]]
    ) -> float:
        """
        Calculate what fraction of a pixel is covered by a box.

        Args:
            px, py: Pixel coordinates
            box_corners: List of 4 corner points defining the box

        Returns:
            Coverage fraction (0.0 to 1.0)
        """
        # Sample the pixel at multiple sub-pixel locations
        samples_per_dim = self.BOX_SAMPLES
        sample_step = 1.0 / samples_per_dim
        
        inside_count = 0
        total_samples = samples_per_dim * samples_per_dim

        for i in range(samples_per_dim):
            for j in range(samples_per_dim):
                sample_x = px + (i + 0.5) * sample_step
                sample_y = py + (j + 0.5) * sample_step

                if self._point_in_polygon(sample_x, sample_y, box_corners):
                    inside_count += 1

        return inside_count / total_samples

    @staticmethod
    def _points_in_polygon_array(
        xs: np.ndarray,
        ys: np.ndarray,
        polygon: List[Tuple[float, float]]
    ) -> np.ndarray:
        """Vectorized point-in-polygon test for arrays of coordinates."""
        poly = np.asarray(polygon, dtype=np.float64)
        inside = np.zeros(xs.shape, dtype=bool)
        x1, y1 = poly[-1]
        eps = np.finfo(float).eps

        for x2, y2 in poly:
            intersects = ((y2 > ys) != (y1 > ys))
            xinters = np.where(
                np.abs(y1 - y2) < eps,
                x2,
                ((x1 - x2) * (ys - y2) / (y1 - y2)) + x2
            )
            inside ^= intersects & (xs < xinters)
            x1, y1 = x2, y2

        return inside

    @staticmethod
    def _point_in_polygon(x: float, y: float, polygon: List[Tuple[float, float]]) -> bool:
        """
        Check if a point is inside a polygon using ray casting algorithm.

        Args:
            x, y: Point coordinates
            polygon: List of (x, y) tuples defining polygon vertices

        Returns:
            True if point is inside polygon, False otherwise
        """
        n = len(polygon)
        inside = False

        p1x, p1y = polygon[0]
        for i in range(1, n + 1):
            p2x, p2y = polygon[i % n]
            if y > min(p1y, p2y):
                if y <= max(p1y, p2y):
                    if x <= max(p1x, p2x):
                        if p1y != p2y:
                            xinters = (y - p1y) * (p2x - p1x) / (p2y - p1y) + p1x
                        else:
                            xinters = p1x
                        if p1x == p2x or x <= xinters:
                            inside = not inside
            p1x, p1y = p2x, p2y

        return inside
