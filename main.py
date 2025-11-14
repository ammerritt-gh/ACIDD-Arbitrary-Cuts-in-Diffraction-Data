#!/usr/bin/env python3
"""PySide6-based GUI launcher for the Arby-Cut ImgReader using QDockWidget."""

from __future__ import annotations

import os
import sys
import numpy as np
from PIL import Image
from PIL import ImageQt

from PySide6.QtWidgets import (
    QApplication, QMainWindow, QDockWidget, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QSlider, QLineEdit, QRadioButton, QButtonGroup,
    QTextEdit, QFileDialog, QMessageBox, QGroupBox, QFrame, QScrollArea, QMenuBar, QMenu
)
from PySide6.QtCore import Qt, QTimer, QRectF, QPointF
from PySide6.QtGui import QPixmap, QImage, QAction, QWheelEvent

from arby_cut import ImgReader


class ImgReaderApp(QMainWindow):
    """PySide6 interface providing image preview and hover-based pixel data."""

    MAX_DISPLAY_WIDTH = 900
    MAX_DISPLAY_HEIGHT = 700
    INTENSITY_MAX_VALUE = 1000.0

    def __init__(self) -> None:
        super().__init__()
        
        self.setWindowTitle("Arby-Cut Img Reader")
        self.setGeometry(100, 100, 1200, 900)
        self.setMinimumSize(800, 700)
        
        self.reader: ImgReader | None = None
        self.current_filepath: str | None = None
        self.pixmap: QPixmap | None = None
        self.display_scale: float = 1.0
        self.zoom_factor: float = 1.0
        self.image_size: tuple[int, int] = (0, 0)
        self.data_min: float | None = None
        self.data_max: float | None = None
        self.low_value: float = 0.0
        self.high_value: float = 1.0
        self.intensity_mode: str = "linear"
        self._slider_update_in_progress = False
        
        # Create central widget (empty, we use docks)
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        
        # Create dock widgets (store references)
        self.file_dock = self._create_file_dock()
        self.plot_dock = self._create_plot_dock()
        self.view_controls_dock = self._create_view_controls_dock()
        
        # Set initial dock layout
        self.setCorner(Qt.Corner.TopLeftCorner, Qt.DockWidgetArea.LeftDockWidgetArea)
        self.setCorner(Qt.Corner.BottomLeftCorner, Qt.DockWidgetArea.LeftDockWidgetArea)
        
        # Create menu bar for restoring docks
        self._create_menu_bar()
        
    def _create_file_dock(self) -> QDockWidget:
        """Create dock for file loading and metadata."""
        dock = QDockWidget("File Information", self)
        dock.setAllowedAreas(Qt.DockWidgetArea.LeftDockWidgetArea | Qt.DockWidgetArea.RightDockWidgetArea)
        # Prevent accidental closure
        dock.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetMovable | QDockWidget.DockWidgetFeature.DockWidgetFloatable)
        
        widget = QWidget()
        layout = QVBoxLayout()
        
        # Load button
        load_btn = QPushButton("Load .img File")
        load_btn.clicked.connect(self.load_file)
        layout.addWidget(load_btn)
        
        # Status label
        self.status_label = QLabel("No file loaded. Click the button to select an .img file.")
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)
        
        # Separator
        line = QFrame()
        line.setFrameShape(QFrame.Shape.HLine)
        line.setFrameShadow(QFrame.Shadow.Sunken)
        layout.addWidget(line)
        
        # Details text area
        self.details_text = QTextEdit()
        self.details_text.setReadOnly(True)
        self.details_text.setPlainText("Load an image to see metadata, statistics, and interactively inspect pixels.")
        layout.addWidget(self.details_text)
        
        widget.setLayout(layout)
        dock.setWidget(widget)
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, dock)
        return dock
        
    def _create_plot_dock(self) -> QDockWidget:
        """Create dock for main plot display."""
        dock = QDockWidget("Image Display", self)
        dock.setAllowedAreas(Qt.DockWidgetArea.AllDockWidgetAreas)
        # Prevent accidental closure
        dock.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetMovable | QDockWidget.DockWidgetFeature.DockWidgetFloatable)
        
        widget = QWidget()
        layout = QVBoxLayout()
        
        # Zoom controls
        zoom_layout = QHBoxLayout()
        zoom_layout.addWidget(QLabel("Zoom:"))
        self.zoom_in_btn = QPushButton("+")
        self.zoom_in_btn.setMaximumWidth(40)
        self.zoom_in_btn.clicked.connect(self.zoom_in)
        zoom_layout.addWidget(self.zoom_in_btn)
        self.zoom_out_btn = QPushButton("-")
        self.zoom_out_btn.setMaximumWidth(40)
        self.zoom_out_btn.clicked.connect(self.zoom_out)
        zoom_layout.addWidget(self.zoom_out_btn)
        self.zoom_reset_btn = QPushButton("Reset")
        self.zoom_reset_btn.setMaximumWidth(60)
        self.zoom_reset_btn.clicked.connect(self.zoom_reset)
        zoom_layout.addWidget(self.zoom_reset_btn)
        self.zoom_label = QLabel("100%")
        self.zoom_label.setMinimumWidth(50)
        zoom_layout.addWidget(self.zoom_label)
        zoom_layout.addStretch()
        layout.addLayout(zoom_layout)
        
        # Scroll area for image canvas
        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(False)
        scroll_area.setStyleSheet("QScrollArea { background-color: #111111; }")
        
        # Image canvas
        self.canvas_label = QLabel()
        self.canvas_label.setStyleSheet("QLabel { background-color: #111111; }")
        self.canvas_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.canvas_label.setMouseTracking(True)
        self.canvas_label.mouseMoveEvent = self.on_canvas_motion
        self.canvas_label.wheelEvent = self.on_canvas_wheel
        
        scroll_area.setWidget(self.canvas_label)
        layout.addWidget(scroll_area)
        
        # Cursor info label
        self.cursor_label = QLabel("Hover over the image to inspect pixels.")
        self.cursor_label.setStyleSheet("QLabel { font-family: 'Courier New', monospace; }")
        layout.addWidget(self.cursor_label)
        
        widget.setLayout(layout)
        dock.setWidget(widget)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, dock)
        return dock
        
    def _create_view_controls_dock(self) -> QDockWidget:
        """Create dock for view controls (intensity scaling)."""
        dock = QDockWidget("View Controls", self)
        dock.setAllowedAreas(Qt.DockWidgetArea.LeftDockWidgetArea | Qt.DockWidgetArea.RightDockWidgetArea | Qt.DockWidgetArea.BottomDockWidgetArea)
        # Prevent accidental closure
        dock.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetMovable | QDockWidget.DockWidgetFeature.DockWidgetFloatable)
        
        widget = QWidget()
        layout = QVBoxLayout()
        
        # Intensity scaling group
        intensity_group = QGroupBox("Intensity Scaling")
        intensity_layout = QVBoxLayout()
        
        # Min value slider
        min_layout = QHBoxLayout()
        min_layout.addWidget(QLabel("Min value:"))
        self.low_slider = QSlider(Qt.Orientation.Horizontal)
        self.low_slider.setMinimum(0)
        self.low_slider.setMaximum(1000)
        self.low_slider.setValue(0)
        self.low_slider.setEnabled(False)
        self.low_slider.valueChanged.connect(self.on_low_slider_change)
        min_layout.addWidget(self.low_slider, 1)
        self.low_entry = QLineEdit("0.0")
        self.low_entry.setMaximumWidth(80)
        self.low_entry.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.low_entry.returnPressed.connect(self.on_low_entry_commit)
        self.low_entry.editingFinished.connect(self.on_low_entry_commit)
        min_layout.addWidget(self.low_entry)
        self.low_label = QLabel("min")
        self.low_label.setMinimumWidth(100)
        min_layout.addWidget(self.low_label)
        intensity_layout.addLayout(min_layout)
        
        # Max value slider
        max_layout = QHBoxLayout()
        max_layout.addWidget(QLabel("Max value:"))
        self.high_slider = QSlider(Qt.Orientation.Horizontal)
        self.high_slider.setMinimum(0)
        self.high_slider.setMaximum(1000)
        self.high_slider.setValue(1000)
        self.high_slider.setEnabled(False)
        self.high_slider.valueChanged.connect(self.on_high_slider_change)
        max_layout.addWidget(self.high_slider, 1)
        self.high_entry = QLineEdit("1.0")
        self.high_entry.setMaximumWidth(80)
        self.high_entry.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.high_entry.returnPressed.connect(self.on_high_entry_commit)
        self.high_entry.editingFinished.connect(self.on_high_entry_commit)
        max_layout.addWidget(self.high_entry)
        self.high_label = QLabel("max")
        self.high_label.setMinimumWidth(100)
        max_layout.addWidget(self.high_label)
        intensity_layout.addLayout(max_layout)
        
        # Scale mode radio buttons
        mode_layout = QHBoxLayout()
        mode_layout.addWidget(QLabel("Scale:"))
        self.scale_button_group = QButtonGroup()
        self.linear_radio = QRadioButton("Linear")
        self.linear_radio.setChecked(True)
        self.linear_radio.toggled.connect(self.on_intensity_mode_change)
        self.scale_button_group.addButton(self.linear_radio)
        mode_layout.addWidget(self.linear_radio)
        self.log_radio = QRadioButton("Log")
        self.log_radio.toggled.connect(self.on_intensity_mode_change)
        self.scale_button_group.addButton(self.log_radio)
        mode_layout.addWidget(self.log_radio)
        mode_layout.addStretch()
        intensity_layout.addLayout(mode_layout)
        
        intensity_group.setLayout(intensity_layout)
        layout.addWidget(intensity_group)
        layout.addStretch()
        
        widget.setLayout(layout)
        dock.setWidget(widget)
        self.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, dock)
        return dock
    
    def _create_menu_bar(self) -> None:
        """Create menu bar with View menu for restoring docks."""
        menubar = self.menuBar()
        
        # View menu
        view_menu = menubar.addMenu("&View")
        
        # Add dock toggle actions
        view_menu.addAction(self.file_dock.toggleViewAction())
        view_menu.addAction(self.plot_dock.toggleViewAction())
        view_menu.addAction(self.view_controls_dock.toggleViewAction())
    
    def zoom_in(self) -> None:
        """Zoom in on the image."""
        self.zoom_factor *= 1.2
        self._update_zoom_display()
    
    def zoom_out(self) -> None:
        """Zoom out on the image."""
        self.zoom_factor /= 1.2
        if self.zoom_factor < 0.1:
            self.zoom_factor = 0.1
        self._update_zoom_display()
    
    def zoom_reset(self) -> None:
        """Reset zoom to 100%."""
        self.zoom_factor = 1.0
        self._update_zoom_display()
    
    def _update_zoom_display(self) -> None:
        """Update the zoom label and refresh canvas."""
        self.zoom_label.setText(f"{int(self.zoom_factor * 100)}%")
        self._refresh_canvas()
    
    def on_canvas_wheel(self, event: QWheelEvent) -> None:
        """Handle mouse wheel for zooming."""
        if event.angleDelta().y() > 0:
            self.zoom_in()
        else:
            self.zoom_out()
        event.accept()
        
    def load_file(self) -> None:
        """Open a file dialog and load the selected .img file."""
        filepath, _ = QFileDialog.getOpenFileName(
            self,
            "Select .img file",
            "",
            "IMG files (*.img);;All files (*)"
        )
        if not filepath:
            return
        
        try:
            if self.reader:
                self.reader.close()
            self.reader = ImgReader(filepath)
            self.current_filepath = filepath
            data = self.reader.get_data()
            height, width = data.shape
            self.status_label.setText(
                f"Loaded file: {os.path.basename(filepath)} | Dimensions: {width} x {height} (width x height)"
            )
            self._configure_intensity_controls(data)
            self._update_canvas(data)
            self.show_file_summary()
        except Exception as exc:
            QMessageBox.critical(self, "Failed to load image", str(exc))
            if self.reader:
                self.reader.close()
                self.reader = None
            self.current_filepath = None
            self.details_text.setPlainText("Unable to load file. Please select another .img file.")
    
    def closeEvent(self, event) -> None:
        """Cleanup and close the application."""
        if self.reader:
            self.reader.close()
            self.reader = None
        event.accept()
    
    def show_file_summary(self) -> None:
        """Populate the details panel with quick stats and header info."""
        if not self.reader:
            self.details_text.setPlainText("Reader not initialized.")
            return
        
        try:
            data = self.reader.get_data()
            height, width = data.shape
            stats = {
                "min": float(data.min()),
                "max": float(data.max()),
                "mean": float(data.mean()),
            }
            center_value = float(data[height // 2, width // 2])
            header = self.reader.get_header()
        except Exception as exc:
            self.details_text.setPlainText(f"Unable to compute summary: {exc}")
            return
        
        header_lines = []
        if header:
            for key in list(header.keys())[:8]:
                value = header[key]
                header_lines.append(f"  {key}: {value}")
        else:
            header_lines.append("  <no metadata in header>")
        
        filepath_display = self.current_filepath or "<unknown file>"
        
        summary = (
            f"File: {filepath_display}\n"
            f"Shape: {width} x {height} (width x height)\n"
            f"Pixel stats (all values inclusive):\n"
            f"  min: {stats['min']:.3f}\n"
            f"  max: {stats['max']:.3f}\n"
            f"  mean: {stats['mean']:.3f}\n"
            f"  center pixel value: {center_value:.3f}\n\n"
            f"Header preview (first {len(header_lines)} entries):\n"
            + "\n".join(header_lines)
        )
        
        self.details_text.setPlainText(summary)
    
    def _update_canvas(self, data: np.ndarray) -> None:
        """Render the image data onto the canvas."""
        if data.size == 0:
            self.canvas_label.clear()
            self.pixmap = None
            self.image_size = (0, 0)
            self.display_scale = 1.0
            return
        
        normalized, low_value, high_value = self._normalize_image(
            data,
            self.low_value,
            self.high_value,
            self.intensity_mode,
        )
        self.low_value = low_value
        self.high_value = high_value
        self._update_intensity_labels(low_value, high_value)
        self._update_slider_values(low_value, high_value)
        
        height, width = normalized.shape
        
        # Apply zoom factor to the display
        base_scale = min(
            self.MAX_DISPLAY_WIDTH / width,
            self.MAX_DISPLAY_HEIGHT / height,
            1.0,
        )
        scale = base_scale * self.zoom_factor
        display_width = max(1, int(width * scale))
        display_height = max(1, int(height * scale))
        
        image = Image.fromarray(normalized, mode="L")
        if scale != 1.0:
            image = image.resize((display_width, display_height), Image.Resampling.BILINEAR)
        
        # Convert PIL Image to QPixmap
        qimage = ImageQt.toqimage(image)
        self.pixmap = QPixmap.fromImage(qimage)
        self.canvas_label.setPixmap(self.pixmap)
        self.canvas_label.resize(display_width, display_height)
        self.image_size = (width, height)
        self.display_scale = scale if scale > 0 else 1.0
    
    def _configure_intensity_controls(self, data: np.ndarray) -> None:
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
            # Cap the auto_high to INTENSITY_MAX_VALUE for better slider usability
            auto_high = min(data_max, self.INTENSITY_MAX_VALUE)
        
        # Always use data_min and data_max for the actual range
        # This allows sliders to work properly even with large values
        auto_low = max(data_min, min(auto_low, data_max - 1e-6))
        auto_high = max(auto_low + 1e-6, min(auto_high, data_max))
        
        self.data_min = data_min
        self.data_max = data_max
        
        # Convert to slider range (0-1000)
        self.low_slider.setEnabled(True)
        self.high_slider.setEnabled(True)
        
        self._slider_update_in_progress = True
        self.low_value = auto_low
        self.high_value = auto_high
        self._update_slider_values(auto_low, auto_high)
        self._slider_update_in_progress = False
    
    def _update_slider_values(self, low: float, high: float) -> None:
        """Update slider positions based on data values."""
        if self.data_min is None or self.data_max is None:
            return
        
        # Map data values to slider range (0-1000)
        data_range = self.data_max - self.data_min
        if data_range > 0:
            low_pos = int((low - self.data_min) / data_range * 1000)
            high_pos = int((high - self.data_min) / data_range * 1000)
        else:
            low_pos = 0
            high_pos = 1000
        
        self._slider_update_in_progress = True
        self.low_slider.setValue(low_pos)
        self.high_slider.setValue(high_pos)
        self.low_entry.setText(f"{low:.3g}")
        self.high_entry.setText(f"{high:.3g}")
        self._slider_update_in_progress = False
    
    def on_canvas_motion(self, event) -> None:
        """Handle mouse movement over the canvas to show pixel info."""
        if not self.reader or self.reader.data is None:
            self.cursor_label.setText("Load an image to inspect pixels.")
            return
        
        width, height = self.image_size
        if width == 0 or height == 0:
            return
        
        scale = self.display_scale if self.display_scale else 1.0
        x = int(event.pos().x() / scale)
        y = int(event.pos().y() / scale)
        
        if not (0 <= x < width and 0 <= y < height):
            self.cursor_label.setText("Outside image bounds.")
            return
        
        try:
            pixel_value = self.reader.get_pixel_value(x, y)
            coords = self.reader.get_external_coordinates(x, y)
        except Exception as exc:
            self.cursor_label.setText(f"Error reading pixel: {exc}")
            return
        
        self.cursor_label.setText(
            "x={x}, y={y} | H={H:.3f}, K={K:.3f}, L={L:.3f} | value={val:.3f}".format(
                x=x,
                y=y,
                H=coords.get("H", 0.0),
                K=coords.get("K", 0.0),
                L=coords.get("L", 0.0),
                val=pixel_value,
            )
        )
    
    def _refresh_canvas(self) -> None:
        if not self.reader:
            return
        try:
            data = self.reader.get_data()
        except Exception:
            return
        self._update_canvas(data)
    
    def on_low_slider_change(self, value: int) -> None:
        if self._slider_update_in_progress or self.data_min is None or self.data_max is None:
            return
        
        self._slider_update_in_progress = True
        
        # Convert slider value (0-1000) to data value
        data_range = self.data_max - self.data_min
        val = self.data_min + (value / 1000.0) * data_range
        
        high = self.high_value
        if val >= high:
            val = high - 1e-6
        val = max(self.data_min, min(val, self.data_max))
        
        self.low_value = val
        self.low_entry.setText(f"{val:.3g}")
        self._slider_update_in_progress = False
        self._refresh_canvas()
    
    def on_high_slider_change(self, value: int) -> None:
        if self._slider_update_in_progress or self.data_min is None or self.data_max is None:
            return
        
        self._slider_update_in_progress = True
        
        # Convert slider value (0-1000) to data value
        data_range = self.data_max - self.data_min
        val = self.data_min + (value / 1000.0) * data_range
        
        low = self.low_value
        if val <= low:
            val = low + 1e-6
        val = max(self.data_min, min(val, self.data_max))
        
        self.high_value = val
        self.high_entry.setText(f"{val:.3g}")
        self._slider_update_in_progress = False
        self._refresh_canvas()
    
    def on_intensity_mode_change(self) -> None:
        if self.linear_radio.isChecked():
            self.intensity_mode = "linear"
        else:
            self.intensity_mode = "log"
        self._refresh_canvas()
    
    def on_low_entry_commit(self) -> None:
        try:
            value = float(self.low_entry.text().strip())
        except ValueError:
            self.low_entry.setText(f"{self.low_value:.3g}")
            return
        
        if self.data_min is not None and self.data_max is not None:
            value = max(self.data_min, min(value, self.data_max))
            if value >= self.high_value:
                value = self.high_value - 1e-6
            self.low_value = value
            self._update_slider_values(self.low_value, self.high_value)
            self._refresh_canvas()
    
    def on_high_entry_commit(self) -> None:
        try:
            value = float(self.high_entry.text().strip())
        except ValueError:
            self.high_entry.setText(f"{self.high_value:.3g}")
            return
        
        if self.data_min is not None and self.data_max is not None:
            value = max(self.data_min, min(value, self.data_max))
            if value <= self.low_value:
                value = self.low_value + 1e-6
            self.high_value = value
            self._update_slider_values(self.low_value, self.high_value)
            self._refresh_canvas()
    
    def _update_intensity_labels(self, low_value: float, high_value: float) -> None:
        self.low_label.setText(f"{low_value:.3g}")
        self.high_label.setText(f"{high_value:.3g}")
    
    @staticmethod
    def _normalize_image(
        data: np.ndarray,
        low_value: float,
        high_value: float,
        mode: str,
    ) -> tuple[np.ndarray, float, float]:
        """Normalize raw data to 8-bit grayscale using explicit thresholds."""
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


def main() -> None:
    """Entrypoint that launches the PySide6 application."""
    app = QApplication(sys.argv)
    window = ImgReaderApp()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
