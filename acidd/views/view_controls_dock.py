from __future__ import annotations

from PySide6.QtWidgets import (
    QDockWidget, QWidget, QVBoxLayout, QGroupBox, QHBoxLayout, QLabel,
    QSlider, QLineEdit, QRadioButton, QButtonGroup
)
from PySide6.QtCore import Qt


def create_view_controls_dock(parent) -> QDockWidget:
    dock = QDockWidget("View Controls", parent)
    dock.setObjectName("ViewControlsDock")
    dock.setAllowedAreas(Qt.DockWidgetArea.LeftDockWidgetArea | Qt.DockWidgetArea.RightDockWidgetArea | Qt.DockWidgetArea.BottomDockWidgetArea)
    dock.setFeatures(
        QDockWidget.DockWidgetFeature.DockWidgetMovable
        | QDockWidget.DockWidgetFeature.DockWidgetFloatable
        | QDockWidget.DockWidgetFeature.DockWidgetClosable
    )

    widget = QWidget()
    layout = QVBoxLayout()
    layout.setContentsMargins(6, 6, 6, 6)
    layout.setSpacing(4)

    intensity_group = QGroupBox("Intensity Scaling")
    intensity_layout = QVBoxLayout()
    intensity_layout.setContentsMargins(6, 4, 6, 4)
    intensity_layout.setSpacing(4)

    min_layout = QHBoxLayout()
    min_layout.addWidget(QLabel("Min value:"))
    parent.low_slider = QSlider(Qt.Orientation.Horizontal)
    parent.low_slider.setMinimum(0)
    parent.low_slider.setMaximum(20)
    parent.low_slider.setValue(0)
    parent.low_slider.setEnabled(False)
    parent.low_slider.valueChanged.connect(parent.on_low_slider_change)
    min_layout.addWidget(parent.low_slider, 1)
    parent.low_entry = QLineEdit("0.0")
    parent.low_entry.setMaximumWidth(80)
    parent.low_entry.setAlignment(Qt.AlignmentFlag.AlignRight)
    parent.low_entry.returnPressed.connect(parent.on_low_entry_commit)
    parent.low_entry.editingFinished.connect(parent.on_low_entry_commit)
    min_layout.addWidget(parent.low_entry)
    # Kept for _update_intensity_labels() but not shown: it duplicated the entry
    # value and its 100px min-width blew out the narrow left column.
    parent.low_label = QLabel("min")
    parent.low_label.setVisible(False)
    intensity_layout.addLayout(min_layout)

    max_layout = QHBoxLayout()
    max_layout.addWidget(QLabel("Max value:"))
    parent.high_slider = QSlider(Qt.Orientation.Horizontal)
    parent.high_slider.setMinimum(0)
    parent.high_slider.setMaximum(1000)
    parent.high_slider.setValue(1000)
    parent.high_slider.setEnabled(False)
    parent.high_slider.valueChanged.connect(parent.on_high_slider_change)
    max_layout.addWidget(parent.high_slider, 1)
    parent.high_entry = QLineEdit("1.0")
    parent.high_entry.setMaximumWidth(80)
    parent.high_entry.setAlignment(Qt.AlignmentFlag.AlignRight)
    parent.high_entry.returnPressed.connect(parent.on_high_entry_commit)
    parent.high_entry.editingFinished.connect(parent.on_high_entry_commit)
    max_layout.addWidget(parent.high_entry)
    # Kept for _update_intensity_labels() but not shown (see low_label above).
    parent.high_label = QLabel("max")
    parent.high_label.setVisible(False)
    intensity_layout.addLayout(max_layout)

    mode_layout = QHBoxLayout()
    mode_layout.addWidget(QLabel("Scale:"))
    parent.scale_button_group = QButtonGroup()
    parent.linear_radio = QRadioButton("Linear")
    parent.linear_radio.setChecked(True)
    parent.linear_radio.toggled.connect(parent.on_intensity_mode_change)
    parent.scale_button_group.addButton(parent.linear_radio)
    mode_layout.addWidget(parent.linear_radio)
    parent.log_radio = QRadioButton("Log")
    parent.log_radio.toggled.connect(parent.on_intensity_mode_change)
    parent.scale_button_group.addButton(parent.log_radio)
    mode_layout.addWidget(parent.log_radio)
    mode_layout.addStretch()
    intensity_layout.addLayout(mode_layout)

    intensity_group.setLayout(intensity_layout)
    layout.addWidget(intensity_group)
    layout.addStretch()

    widget.setLayout(layout)
    dock.setWidget(widget)
    parent.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, dock)
    return dock
