"""Areas dock: create and manage 2-D circular integration regions.

Parallel to :class:`~arby_cut.views.cuts_dock.CutsDock` but far simpler: a circle
has no orientation, endpoints, or bin/step -- just a center and a radius found by
the integrator. Each list item stores its area-data dict in ``UserRole`` and its
color name in ``UserRole + 1`` (same convention as CutsDock).
"""

from __future__ import annotations

from PySide6.QtWidgets import (
    QDockWidget, QWidget, QVBoxLayout, QHBoxLayout, QGroupBox,
    QPushButton, QListWidget, QListWidgetItem, QLabel, QMenu,
)
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QBrush


class AreasDock(QDockWidget):
    """Dock for placing 2-D integrated-area circles and listing their results."""

    area_mode_toggled = Signal(bool)
    area_selected = Signal(int)     # row of the selected area
    rename_area_requested = Signal(int)  # row index to rename
    delete_area_clicked = Signal()
    area_autocenter_clicked = Signal()
    area_trim_clicked = Signal()

    def __init__(self, parent=None):
        super().__init__("Areas", parent)
        self.setObjectName("AreasDock")
        self.setAllowedAreas(Qt.DockWidgetArea.AllDockWidgetAreas)
        self.setFeatures(
            QDockWidget.DockWidgetFeature.DockWidgetMovable
            | QDockWidget.DockWidgetFeature.DockWidgetFloatable
            | QDockWidget.DockWidgetFeature.DockWidgetClosable
        )
        self._init_ui()

    def _init_ui(self):
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(6)

        controls_group = QGroupBox("Area Controls")
        controls_layout = QVBoxLayout()
        controls_layout.setContentsMargins(6, 4, 6, 4)
        controls_layout.setSpacing(4)

        self.area_mode_btn = QPushButton("Integrate Area")
        self.area_mode_btn.setCheckable(True)
        self.area_mode_btn.setToolTip(
            "Toggle: click near a peak to snap onto its center, grow a circle until\n"
            "the intensity flattens into background, and report the integrated intensity."
        )
        self.area_mode_btn.setAutoDefault(False)
        self.area_mode_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        controls_layout.addWidget(self.area_mode_btn)

        self.autocenter_btn = QPushButton("Auto-center")
        self.autocenter_btn.setToolTip(
            "Re-center the selected circle on the peak (snap + 2-D walk), keeping its radius."
        )
        self.autocenter_btn.setAutoDefault(False)
        self.autocenter_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.autocenter_btn.setEnabled(False)
        controls_layout.addWidget(self.autocenter_btn)

        self.trim_btn = QPushButton("Trim Area")
        self.trim_btn.setToolTip(
            "Shrink/grow the selected circle's radius back to the peak plus a small\n"
            "background shoulder, keeping its center."
        )
        self.trim_btn.setAutoDefault(False)
        self.trim_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.trim_btn.setEnabled(False)
        controls_layout.addWidget(self.trim_btn)

        hint = QLabel("Drag the circle to recenter, or its handle to resize;\nresults update live.")
        hint.setWordWrap(True)
        hint.setStyleSheet("color: gray;")
        controls_layout.addWidget(hint)

        controls_group.setLayout(controls_layout)
        layout.addWidget(controls_group)

        list_group = QGroupBox("Active Areas")
        list_layout = QVBoxLayout()
        list_layout.setContentsMargins(6, 4, 6, 4)
        list_layout.setSpacing(4)

        self.areas_list = QListWidget()
        self.areas_list.setSelectionMode(QListWidget.SelectionMode.SingleSelection)
        self.areas_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.areas_list.customContextMenuRequested.connect(self._on_area_list_context_menu)
        list_layout.addWidget(self.areas_list)

        btn_layout = QHBoxLayout()
        self.delete_area_btn = QPushButton("Delete Area")
        self.delete_area_btn.setEnabled(False)
        btn_layout.addWidget(self.delete_area_btn)
        list_layout.addLayout(btn_layout)

        list_group.setLayout(list_layout)
        layout.addWidget(list_group)
        layout.addStretch()
        self.setWidget(container)

        self.area_mode_btn.toggled.connect(self.area_mode_toggled.emit)
        self.delete_area_btn.clicked.connect(self.delete_area_clicked.emit)
        self.autocenter_btn.clicked.connect(self.area_autocenter_clicked.emit)
        self.trim_btn.clicked.connect(self.area_trim_clicked.emit)
        self.areas_list.currentRowChanged.connect(self._on_area_selected)

    def _on_area_selected(self, row: int) -> None:
        enabled = row >= 0
        self.delete_area_btn.setEnabled(enabled)
        self.autocenter_btn.setEnabled(enabled)
        self.trim_btn.setEnabled(enabled)
        if enabled:
            self.area_selected.emit(row)

    def _on_area_list_context_menu(self, pos) -> None:
        """Right-click menu on the areas list: rename the clicked area."""
        item = self.areas_list.itemAt(pos)
        if item is None:
            return
        row = self.areas_list.row(item)
        menu = QMenu(self.areas_list)
        rename_action = menu.addAction("Rename…")
        chosen = menu.exec(self.areas_list.mapToGlobal(pos))
        if chosen is rename_action:
            self.rename_area_requested.emit(row)

    def set_area_mode(self, active: bool) -> None:
        """Set the toggle state without emitting ``area_mode_toggled``."""
        block = self.area_mode_btn.blockSignals(True)
        self.area_mode_btn.setChecked(active)
        self.area_mode_btn.blockSignals(block)

    def add_area_to_list(self, name: str, area_data: dict) -> None:
        item = QListWidgetItem(name)
        item.setData(Qt.ItemDataRole.UserRole, area_data)
        self.areas_list.addItem(item)
        self.areas_list.setCurrentItem(item)
        stored_color = area_data.get("color") if isinstance(area_data, dict) else None
        if isinstance(stored_color, str):
            color = QColor(stored_color)
            if color.isValid():
                self._apply_item_color(item, color)

    def remove_current_area(self) -> None:
        row = self.areas_list.currentRow()
        if row >= 0:
            self.areas_list.takeItem(row)

    def clear_areas_list(self) -> None:
        self.areas_list.clear()

    def get_current_area_data(self):
        item = self.areas_list.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def set_area_color(self, row: int, color: QColor) -> None:
        item = self.areas_list.item(row)
        if item is not None:
            self._apply_item_color(item, color)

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
