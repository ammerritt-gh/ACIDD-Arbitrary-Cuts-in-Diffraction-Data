from __future__ import annotations

import numpy as np
from typing import Any, Dict, Optional, Tuple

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

    INTENSITY_MAX_VALUE = 1000.0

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
