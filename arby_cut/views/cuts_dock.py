"""
Cuts dock widget for creating and managing arbitrary cuts in image data.
"""

from __future__ import annotations

from PySide6.QtWidgets import (
    QDockWidget, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QGroupBox, QDoubleSpinBox, QListWidget, QListWidgetItem, QCheckBox
)
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QBrush


class CutsDock(QDockWidget):
    """Dock widget for managing cuts in the image."""

    # Signals
    make_cut_clicked = Signal()
    delete_cut_clicked = Signal()
    cut_selected = Signal(int)  # index of selected cut
    bin_size_changed = Signal(float)
    step_size_changed = Signal(float)
    fix_horizontal_changed = Signal(bool)
    fix_vertical_changed = Signal(bool)
    show_boxes_toggled = Signal(bool)

    def __init__(self, parent=None):
        """
        Initialize the cuts dock.

        Args:
            parent: Parent widget (typically the main window)
        """
        super().__init__("Cuts", parent)
        self.setObjectName("CutsDock")
        self.setAllowedAreas(Qt.DockWidgetArea.AllDockWidgetAreas)
        self.setFeatures(
            QDockWidget.DockWidgetFeature.DockWidgetMovable
            | QDockWidget.DockWidgetFeature.DockWidgetFloatable
            | QDockWidget.DockWidgetFeature.DockWidgetClosable
        )
        self._init_ui()

    def _init_ui(self):
        """Initialize the UI components."""
        container = QWidget()
        layout = QVBoxLayout(container)

        # Cut creation controls
        controls_group = QGroupBox("Cut Controls")
        controls_layout = QVBoxLayout()

        self.make_cut_btn = QPushButton("Make Cut")
        self.make_cut_btn.setToolTip("Click to place two markers on the plot to define a cut")
        self.make_cut_btn.setAutoDefault(False)
        self.make_cut_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        controls_layout.addWidget(self.make_cut_btn)

        # Parameters group
        params_layout = QVBoxLayout()
        
        # Bin size control (perpendicular to line)
        bin_layout = QHBoxLayout()
        bin_layout.addWidget(QLabel("Bin size:"))
        self.bin_size_spin = QDoubleSpinBox()
        self.bin_size_spin.setRange(0.1, 100.0)
        self.bin_size_spin.setValue(2.0)
        self.bin_size_spin.setSingleStep(0.1)
        self.bin_size_spin.setDecimals(2)
        self.bin_size_spin.setToolTip("Width of the integration box perpendicular to the cut line")
        bin_layout.addWidget(self.bin_size_spin)
        params_layout.addLayout(bin_layout)

        # Step size control (parallel to line)
        step_layout = QHBoxLayout()
        step_layout.addWidget(QLabel("Step size:"))
        self.step_size_spin = QDoubleSpinBox()
        self.step_size_spin.setRange(0.1, 100.0)
        self.step_size_spin.setValue(5.0)
        self.step_size_spin.setSingleStep(0.1)
        self.step_size_spin.setDecimals(2)
        self.step_size_spin.setToolTip("Distance between integration boxes along the cut line")
        step_layout.addWidget(self.step_size_spin)
        params_layout.addLayout(step_layout)

        controls_layout.addLayout(params_layout)
        controls_group.setLayout(controls_layout)
        layout.addWidget(controls_group)

        # Cut list (for managing multiple cuts)
        list_group = QGroupBox("Active Cuts")
        list_layout = QVBoxLayout()
        
        self.cuts_list = QListWidget()
        self.cuts_list.setSelectionMode(QListWidget.SelectionMode.SingleSelection)
        list_layout.addWidget(self.cuts_list)

        btn_layout = QHBoxLayout()
        self.delete_cut_btn = QPushButton("Delete Cut")
        self.delete_cut_btn.setEnabled(False)
        btn_layout.addWidget(self.delete_cut_btn)
        list_layout.addLayout(btn_layout)

        list_group.setLayout(list_layout)
        layout.addWidget(list_group)

        layout.addLayout(self._create_constraint_controls())
        layout.addLayout(self._create_visualization_controls())
        layout.addStretch()
        self.setWidget(container)

        # Connect signals
        self.make_cut_btn.clicked.connect(self._on_make_cut_clicked)
        self.delete_cut_btn.clicked.connect(self._on_delete_cut_clicked)
        self.cuts_list.currentRowChanged.connect(self._on_cut_selected)
        self.bin_size_spin.valueChanged.connect(self._on_bin_size_changed)
        self.step_size_spin.valueChanged.connect(self._on_step_size_changed)
        self.fix_horizontal_btn.toggled.connect(self._on_fix_horizontal_toggled)
        self.fix_vertical_btn.toggled.connect(self._on_fix_vertical_toggled)
        self.show_boxes_check.toggled.connect(self.show_boxes_toggled.emit)

    def _on_make_cut_clicked(self):
        """Handle make cut button click."""
        self.make_cut_clicked.emit()

    def _on_delete_cut_clicked(self):
        """Handle delete cut button click."""
        self.delete_cut_clicked.emit()

    def _on_cut_selected(self, row):
        """Handle cut selection."""
        self.delete_cut_btn.setEnabled(row >= 0)
        if row >= 0:
            self.cut_selected.emit(row)

    def _on_bin_size_changed(self, value):
        """Handle bin size change."""
        self.bin_size_changed.emit(value)

    def _on_step_size_changed(self, value):
        """Handle step size change."""
        self.step_size_changed.emit(value)

    def add_cut_to_list(self, cut_name: str, cut_data: dict):
        """
        Add a cut to the list.

        Args:
            cut_name: Name/label for the cut
            cut_data: Dictionary containing cut data
        """
        item = QListWidgetItem(cut_name)
        item.setData(Qt.ItemDataRole.UserRole, cut_data)
        self.cuts_list.addItem(item)
        self.cuts_list.setCurrentItem(item)
        stored_color = cut_data.get("color") if isinstance(cut_data, dict) else None
        if isinstance(stored_color, str):
            color = QColor(stored_color)
            if color.isValid():
                self._apply_item_color(item, color)

    def remove_current_cut(self):
        """Remove the currently selected cut from the list."""
        row = self.cuts_list.currentRow()
        if row >= 0:
            self.cuts_list.takeItem(row)

    def clear_cuts_list(self):
        """Clear all cuts from the list."""
        self.cuts_list.clear()

    def set_cut_color(self, row: int, color: QColor) -> None:
        item = self.cuts_list.item(row)
        if item is None:
            return
        self._apply_item_color(item, color)

    def get_cut_color(self, row: int) -> QColor | None:
        item = self.cuts_list.item(row)
        if item is None:
            return None
        stored = item.data(Qt.ItemDataRole.UserRole + 1)
        if isinstance(stored, str):
            candidate = QColor(stored)
            if candidate.isValid():
                return candidate
        data = item.data(Qt.ItemDataRole.UserRole)
        if isinstance(data, dict):
            color_name = data.get("color")
            if isinstance(color_name, str):
                candidate = QColor(color_name)
                if candidate.isValid():
                    return candidate
        return None

    def refresh_cut_colors(self) -> None:
        for row in range(self.cuts_list.count()):
            color = self.get_cut_color(row)
            if color is not None:
                self.set_cut_color(row, color)

    def _apply_item_color(self, item: QListWidgetItem, color: QColor) -> None:
        bg = QColor(color)
        bg.setAlpha(60)
        item.setBackground(QBrush(bg))
        text_color = QColor(Qt.GlobalColor.black) if self._is_light_color(bg) else QColor(Qt.GlobalColor.white)
        item.setForeground(QBrush(text_color))
        item.setData(Qt.ItemDataRole.UserRole + 1, color.name())

    @staticmethod
    def _is_light_color(color: QColor) -> bool:
        return (0.299 * color.red() + 0.587 * color.green() + 0.114 * color.blue()) > 186

    def get_current_cut_data(self):
        """Get the data for the currently selected cut."""
        item = self.cuts_list.currentItem()
        if item:
            return item.data(Qt.ItemDataRole.UserRole)
        return None

    def get_bin_size(self) -> float:
        """Get the current bin size value."""
        return self.bin_size_spin.value()

    def get_step_size(self) -> float:
        """Get the current step size value."""
        return self.step_size_spin.value()

    def set_cut_active(self, active: bool):
        """Enable or disable cut creation mode."""
        self.make_cut_btn.setChecked(active) if hasattr(self.make_cut_btn, 'setChecked') else None

    def _create_constraint_controls(self):
        layout = QHBoxLayout()
        self.fix_horizontal_btn = QPushButton("Fix Horizontal")
        self.fix_horizontal_btn.setCheckable(True)
        layout.addWidget(self.fix_horizontal_btn)

        self.fix_vertical_btn = QPushButton("Fix Vertical")
        self.fix_vertical_btn.setCheckable(True)
        layout.addWidget(self.fix_vertical_btn)
        layout.addStretch()
        return layout

    def _create_visualization_controls(self):
        layout = QHBoxLayout()
        self.show_boxes_check = QCheckBox("Show Integration Boxes")
        self.show_boxes_check.setToolTip("Toggle visualization of integration bins along the cut")
        layout.addWidget(self.show_boxes_check)
        layout.addStretch()
        return layout

    def _on_fix_horizontal_toggled(self, checked: bool):
        self._sync_horizontal_state(checked)
        self.fix_horizontal_changed.emit(checked)

    def _on_fix_vertical_toggled(self, checked: bool):
        self._sync_vertical_state(checked)
        self.fix_vertical_changed.emit(checked)

    def _sync_horizontal_state(self, checked: bool) -> None:
        self.fix_vertical_btn.setEnabled(not checked)
        if checked and self.fix_vertical_btn.isChecked():
            block = self.fix_vertical_btn.blockSignals(True)
            self.fix_vertical_btn.setChecked(False)
            self.fix_vertical_btn.blockSignals(block)

    def _sync_vertical_state(self, checked: bool) -> None:
        self.fix_horizontal_btn.setEnabled(not checked)
        if checked and self.fix_horizontal_btn.isChecked():
            block = self.fix_horizontal_btn.blockSignals(True)
            self.fix_horizontal_btn.setChecked(False)
            self.fix_horizontal_btn.blockSignals(block)

    def set_horizontal_checked(self, checked: bool) -> None:
        block = self.fix_horizontal_btn.blockSignals(True)
        self.fix_horizontal_btn.setChecked(checked)
        self.fix_horizontal_btn.blockSignals(block)
        self._sync_horizontal_state(checked)

    def set_vertical_checked(self, checked: bool) -> None:
        block = self.fix_vertical_btn.blockSignals(True)
        self.fix_vertical_btn.setChecked(checked)
        self.fix_vertical_btn.blockSignals(block)
        self._sync_vertical_state(checked)

    def set_show_boxes_checked(self, checked: bool) -> None:
        block = self.show_boxes_check.blockSignals(True)
        self.show_boxes_check.setChecked(checked)
        self.show_boxes_check.blockSignals(block)
