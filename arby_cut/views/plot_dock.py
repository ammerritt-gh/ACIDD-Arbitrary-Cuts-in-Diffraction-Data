from __future__ import annotations

from PySide6.QtWidgets import (
    QDockWidget, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QScrollArea
)
from PySide6.QtCore import Qt


def create_plot_dock(parent) -> QDockWidget:
    dock = QDockWidget("Image Display", parent)
    dock.setAllowedAreas(Qt.DockWidgetArea.AllDockWidgetAreas)
    dock.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetMovable | QDockWidget.DockWidgetFeature.DockWidgetFloatable)

    widget = QWidget()
    layout = QVBoxLayout()

    zoom_layout = QHBoxLayout()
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

    scroll_area = QScrollArea()
    scroll_area.setWidgetResizable(False)
    scroll_area.setStyleSheet("QScrollArea { background-color: #111111; }")

    parent.canvas_label = QLabel()
    parent.canvas_label.setStyleSheet("QLabel { background-color: #111111; }")
    parent.canvas_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
    parent.canvas_label.setMouseTracking(True)
    parent.canvas_label.mouseMoveEvent = parent.on_canvas_motion
    parent.canvas_label.wheelEvent = parent.on_canvas_wheel

    scroll_area.setWidget(parent.canvas_label)
    layout.addWidget(scroll_area)

    parent.cursor_label = QLabel("Hover over the image to inspect pixels.")
    parent.cursor_label.setStyleSheet("QLabel { font-family: 'Courier New', monospace; }")
    layout.addWidget(parent.cursor_label)

    widget.setLayout(layout)
    dock.setWidget(widget)
    parent.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, dock)
    return dock
