from __future__ import annotations

from PySide6.QtWidgets import (
    QDockWidget, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QScrollArea
)
from PySide6.QtCore import Qt
import pyqtgraph as pg


def create_plot_dock(parent) -> QDockWidget:
    dock = QDockWidget("Image Display", parent)
    dock.setObjectName("ImageDisplayDock")
    dock.setAllowedAreas(Qt.DockWidgetArea.AllDockWidgetAreas)
    dock.setFeatures(
        QDockWidget.DockWidgetFeature.DockWidgetMovable
        | QDockWidget.DockWidgetFeature.DockWidgetFloatable
        | QDockWidget.DockWidgetFeature.DockWidgetClosable
    )

    widget = QWidget()
    layout = QVBoxLayout()
    layout.setContentsMargins(2, 2, 2, 2)
    layout.setSpacing(2)

    zoom_layout = QHBoxLayout()
    zoom_layout.setContentsMargins(0, 0, 0, 0)
    zoom_layout.setSpacing(4)
    zoom_layout.addWidget(QLabel("Zoom:"))
    parent.zoom_in_btn = QPushButton("+")
    parent.zoom_in_btn.setMaximumWidth(40)
    parent.zoom_in_btn.clicked.connect(parent.zoom_in)
    zoom_layout.addWidget(parent.zoom_in_btn)
    parent.zoom_out_btn = QPushButton("-")
    parent.zoom_out_btn.setMaximumWidth(40)
    parent.zoom_out_btn.clicked.connect(parent.zoom_out)
    zoom_layout.addWidget(parent.zoom_out_btn)
    parent.zoom_reset_btn = QPushButton("Reset")
    parent.zoom_reset_btn.setMaximumWidth(60)
    parent.zoom_reset_btn.clicked.connect(parent.zoom_reset)
    zoom_layout.addWidget(parent.zoom_reset_btn)
    parent.zoom_label = QLabel("100%")
    parent.zoom_label.setMinimumWidth(50)
    zoom_layout.addWidget(parent.zoom_label)
    zoom_layout.addStretch()
    layout.addLayout(zoom_layout)

    # Reciprocal-space info bar: crystal system, per-axis pixel sizes in HKL, and
    # the fixed Miller index of the slice.  Populated on file load.
    parent.slice_info_label = QLabel("Load an image to see reciprocal-space pixel sizes.")
    parent.slice_info_label.setStyleSheet(
        "QLabel { font-family: 'Courier New', monospace; padding: 2px 4px; }"
    )
    parent.slice_info_label.setWordWrap(True)
    layout.addWidget(parent.slice_info_label)

    # Create PyQtGraph ImageView for heatmap display
    parent.image_view = pg.ImageView()
    parent.image_view.ui.roiBtn.hide()  # Hide ROI button
    parent.image_view.ui.menuBtn.hide()  # Hide menu button
    parent.image_view.view.setBackgroundColor('#111111')
    # Keep the built-in histogram/colorbar draggable but narrow so the image gets
    # the bulk of the width.
    parent.image_view.ui.histogram.setFixedWidth(110)
    
    # Get the PlotItem for custom mouse events
    parent.plot_item = parent.image_view.getView()
    parent.image_item = parent.image_view.getImageItem()
    
    # Connect mouse events
    parent.image_view.scene.sigMouseMoved.connect(parent.on_canvas_motion)  # type: ignore[attr-defined]
    
    layout.addWidget(parent.image_view)

    parent.cursor_label = QLabel("Hover over the image to inspect pixels.")
    parent.cursor_label.setStyleSheet("QLabel { font-family: 'Courier New', monospace; }")
    layout.addWidget(parent.cursor_label)

    widget.setLayout(layout)
    dock.setWidget(widget)
    parent.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, dock)
    return dock
