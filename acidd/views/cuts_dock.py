"""
Cuts dock widget for creating and managing arbitrary cuts in image data.
"""

from __future__ import annotations

from PySide6.QtWidgets import (
    QDockWidget, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel,
    QPushButton, QGroupBox, QDoubleSpinBox, QListWidget, QListWidgetItem,
    QCheckBox, QRadioButton, QButtonGroup, QComboBox, QMenu
)
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QBrush

from acidd.views.cut_direction_diagram import make_cut_direction_diagram


class CutsDock(QDockWidget):
    """Dock widget for managing cuts in the image."""

    # Signals
    make_cut_clicked = Signal()
    delete_cut_clicked = Signal()
    delete_all_cuts_clicked = Signal()
    auto_center_clicked = Signal()
    fit_cut_clicked = Signal()
    split_peaks_clicked = Signal()
    autocut_mode_toggled = Signal(bool)
    cut_selected = Signal(int)  # index of selected cut
    rename_cut_requested = Signal(int)  # row index to rename
    bin_size_changed = Signal(float)
    step_size_changed = Signal(float)
    fix_horizontal_changed = Signal(bool)
    fix_vertical_changed = Signal(bool)
    fix_longitudinal_changed = Signal(bool)
    fix_transverse_changed = Signal(bool)
    fix_u_changed = Signal(bool)
    fix_v_changed = Signal(bool)
    show_boxes_toggled = Signal(bool)
    units_changed = Signal(str)  # "pixels" or "hkl"
    apply_hkl_endpoints = Signal()
    save_template_clicked = Signal()
    apply_template_clicked = Signal(str)   # template name
    delete_template_clicked = Signal(str)  # template name
    template_selected = Signal(str)        # template name ("" for none)
    auto_apply_toggled = Signal(bool)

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
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(6)

        # Cut creation controls
        controls_group = QGroupBox("Cut Controls")
        controls_layout = QVBoxLayout()
        controls_layout.setContentsMargins(6, 4, 6, 4)
        controls_layout.setSpacing(4)

        self.make_cut_btn = QPushButton("Make Cut")
        self.make_cut_btn.setToolTip("Click to place two markers on the plot to define a cut")
        self.make_cut_btn.setAutoDefault(False)
        self.make_cut_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        controls_layout.addWidget(self.make_cut_btn)

        self.auto_center_btn = QPushButton("Auto-center")
        self.auto_center_btn.setToolTip("Fit the peak under the selected cut and center/trim the cut on it")
        self.auto_center_btn.setAutoDefault(False)
        self.auto_center_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        controls_layout.addWidget(self.auto_center_btn)

        self.fit_cut_btn = QPushButton("Fit Cut")
        self.fit_cut_btn.setToolTip(
            "Fit the peak inside the selected cut and record it — without moving the cut"
        )
        self.fit_cut_btn.setAutoDefault(False)
        self.fit_cut_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        controls_layout.addWidget(self.fit_cut_btn)

        self.split_peaks_btn = QPushButton("Split Peaks")
        self.split_peaks_btn.setToolTip(
            "Detect every peak along the selected cut and replace it with one\n"
            "auto-centered cut per peak"
        )
        self.split_peaks_btn.setAutoDefault(False)
        self.split_peaks_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        controls_layout.addWidget(self.split_peaks_btn)

        self.autocut_mode_btn = QPushButton("Autocut mode")
        self.autocut_mode_btn.setCheckable(True)
        self.autocut_mode_btn.setToolTip(
            "Toggle: click near a peak to drop two perpendicular (image X and Y)\n"
            "cuts through it and auto-center each"
        )
        self.autocut_mode_btn.setAutoDefault(False)
        self.autocut_mode_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        controls_layout.addWidget(self.autocut_mode_btn)

        # Units toggle: define cut sizes in pixels or in reciprocal-lattice units.
        units_layout = QHBoxLayout()
        units_layout.addWidget(QLabel("Units:"))
        self.units_group = QButtonGroup(self)
        self.units_pixels_radio = QRadioButton("Pixels")
        self.units_pixels_radio.setChecked(True)
        self.units_hkl_radio = QRadioButton("HKL (r.l.u.)")
        self.units_hkl_radio.setToolTip(
            "Define bin/step and endpoints in reciprocal-lattice units.\n"
            "Requires an HKL-calibrated (unwarp) image."
        )
        self.units_group.addButton(self.units_pixels_radio)
        self.units_group.addButton(self.units_hkl_radio)
        units_layout.addWidget(self.units_pixels_radio)
        units_layout.addWidget(self.units_hkl_radio)
        units_layout.addStretch()
        controls_layout.addLayout(units_layout)

        # Parameters group: the two spinboxes on the left, direction diagram on the right.
        params_row = QHBoxLayout()
        params_layout = QVBoxLayout()

        # Cut width control: box width PERPENDICULAR to the cut line.
        bin_layout = QHBoxLayout()
        bin_layout.addWidget(QLabel("Cut width (⊥):"))
        self.bin_size_spin = QDoubleSpinBox()
        self.bin_size_spin.setRange(0.1, 1000.0)
        self.bin_size_spin.setValue(1.0)
        self.bin_size_spin.setSingleStep(0.1)
        self.bin_size_spin.setDecimals(2)
        self.bin_size_spin.setSuffix(" px")
        self.bin_size_spin.setToolTip(
            "Integration-box width perpendicular (⊥) to the cut line.\n"
            "Integration is done in pixel space with 5x5 sub-pixel sampling, so "
            "fractional-pixel (sub-r.l.u.) widths and off-diagonal boxes are supported."
        )
        bin_layout.addWidget(self.bin_size_spin)
        params_layout.addLayout(bin_layout)

        # Step control: spacing ALONG the cut line between integration boxes.
        step_layout = QHBoxLayout()
        step_layout.addWidget(QLabel("Step along cut (∥):"))
        self.step_size_spin = QDoubleSpinBox()
        self.step_size_spin.setRange(0.1, 1000.0)
        self.step_size_spin.setValue(1.0)
        self.step_size_spin.setSingleStep(0.1)
        self.step_size_spin.setDecimals(2)
        self.step_size_spin.setSuffix(" px")
        self.step_size_spin.setToolTip(
            "Distance between integration boxes along (∥) the cut line."
        )
        step_layout.addWidget(self.step_size_spin)
        params_layout.addLayout(step_layout)

        params_row.addLayout(params_layout)
        params_row.addStretch()
        params_row.addWidget(make_cut_direction_diagram(), 0, Qt.AlignmentFlag.AlignVCenter)

        controls_layout.addLayout(params_row)
        controls_group.setLayout(controls_layout)
        layout.addWidget(controls_group)

        layout.addWidget(self._create_endpoints_group())

        # Cut list (for managing multiple cuts)
        list_group = QGroupBox("Active Cuts")
        list_layout = QVBoxLayout()
        list_layout.setContentsMargins(6, 4, 6, 4)
        list_layout.setSpacing(4)

        self.cuts_list = QListWidget()
        self.cuts_list.setSelectionMode(QListWidget.SelectionMode.SingleSelection)
        self.cuts_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.cuts_list.customContextMenuRequested.connect(self._on_cut_list_context_menu)
        list_layout.addWidget(self.cuts_list)

        btn_layout = QHBoxLayout()
        self.delete_cut_btn = QPushButton("Delete Cut")
        self.delete_cut_btn.setEnabled(False)
        btn_layout.addWidget(self.delete_cut_btn)
        self.delete_all_cuts_btn = QPushButton("Delete All")
        self.delete_all_cuts_btn.setEnabled(False)
        btn_layout.addWidget(self.delete_all_cuts_btn)
        list_layout.addLayout(btn_layout)

        list_group.setLayout(list_layout)
        layout.addWidget(list_group)

        layout.addWidget(self._create_template_group())

        layout.addLayout(self._create_constraint_controls())
        layout.addLayout(self._create_visualization_controls())
        layout.addStretch()
        self.setWidget(container)

        # Connect signals
        self.make_cut_btn.clicked.connect(self._on_make_cut_clicked)
        self.auto_center_btn.clicked.connect(self.auto_center_clicked.emit)
        self.fit_cut_btn.clicked.connect(self.fit_cut_clicked.emit)
        self.split_peaks_btn.clicked.connect(self.split_peaks_clicked.emit)
        self.autocut_mode_btn.toggled.connect(self.autocut_mode_toggled.emit)
        self.delete_cut_btn.clicked.connect(self._on_delete_cut_clicked)
        self.delete_all_cuts_btn.clicked.connect(self.delete_all_cuts_clicked.emit)
        self.cuts_list.currentRowChanged.connect(self._on_cut_selected)
        self.bin_size_spin.valueChanged.connect(self._on_bin_size_changed)
        self.step_size_spin.valueChanged.connect(self._on_step_size_changed)
        self.fix_horizontal_btn.toggled.connect(
            lambda c: self._on_orientation_toggled("horizontal", c))
        self.fix_vertical_btn.toggled.connect(
            lambda c: self._on_orientation_toggled("vertical", c))
        self.fix_longitudinal_btn.toggled.connect(
            lambda c: self._on_orientation_toggled("longitudinal", c))
        self.fix_transverse_btn.toggled.connect(
            lambda c: self._on_orientation_toggled("transverse", c))
        self.fix_u_btn.toggled.connect(
            lambda c: self._on_orientation_toggled("u", c))
        self.fix_v_btn.toggled.connect(
            lambda c: self._on_orientation_toggled("v", c))
        self.show_boxes_check.toggled.connect(self.show_boxes_toggled.emit)
        self.units_pixels_radio.toggled.connect(self._on_units_toggled)
        self.apply_endpoints_btn.clicked.connect(self.apply_hkl_endpoints.emit)
        self.save_template_btn.clicked.connect(self.save_template_clicked.emit)
        self.apply_template_btn.clicked.connect(self._on_apply_template_clicked)
        self.delete_template_btn.clicked.connect(self._on_delete_template_clicked)
        self.template_combo.currentIndexChanged.connect(self._on_template_combo_changed)
        self.auto_apply_check.toggled.connect(self.auto_apply_toggled.emit)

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

    def _on_cut_list_context_menu(self, pos):
        """Right-click menu on the cuts list: rename the clicked cut."""
        item = self.cuts_list.itemAt(pos)
        if item is None:
            return
        row = self.cuts_list.row(item)
        menu = QMenu(self.cuts_list)
        rename_action = menu.addAction("Rename…")
        chosen = menu.exec(self.cuts_list.mapToGlobal(pos))
        if chosen is rename_action:
            self.rename_cut_requested.emit(row)

    def _create_endpoints_group(self) -> QGroupBox:
        """Group for reading/setting the cut endpoints in HKL (shown in HKL mode)."""
        self.endpoints_group = QGroupBox("Endpoints (HKL)")
        grid = QGridLayout()
        grid.setContentsMargins(6, 4, 6, 4)
        grid.setSpacing(4)
        grid.addWidget(QLabel("H"), 0, 1)
        grid.addWidget(QLabel("K"), 0, 2)
        grid.addWidget(QLabel("L"), 0, 3)
        grid.addWidget(QLabel("Start"), 1, 0)
        grid.addWidget(QLabel("End"), 2, 0)

        def _make_spin() -> QDoubleSpinBox:
            spin = QDoubleSpinBox()
            spin.setRange(-1000.0, 1000.0)
            spin.setDecimals(4)
            spin.setSingleStep(0.01)
            return spin

        self.start_hkl_spins = [_make_spin() for _ in range(3)]
        self.end_hkl_spins = [_make_spin() for _ in range(3)]
        for col, spin in enumerate(self.start_hkl_spins, start=1):
            grid.addWidget(spin, 1, col)
        for col, spin in enumerate(self.end_hkl_spins, start=1):
            grid.addWidget(spin, 2, col)

        self.apply_endpoints_btn = QPushButton("Set endpoints")
        self.apply_endpoints_btn.setToolTip(
            "Move the active cut's Start/End markers to these HKL coordinates "
            "(projected into the slice plane)."
        )
        grid.addWidget(self.apply_endpoints_btn, 3, 0, 1, 4)

        self.endpoints_group.setLayout(grid)
        self.endpoints_group.setVisible(False)
        return self.endpoints_group

    def _create_template_group(self) -> QGroupBox:
        """Group for saving the current cuts as a template and applying templates."""
        group = QGroupBox("Cut Template")
        vbox = QVBoxLayout()
        vbox.setContentsMargins(6, 4, 6, 4)
        vbox.setSpacing(4)

        self.template_combo = QComboBox()
        self.template_combo.setToolTip("Saved cut templates. The selected one is used by Apply and auto-apply.")
        vbox.addWidget(self.template_combo)

        btn_row = QHBoxLayout()
        self.save_template_btn = QPushButton("Save as template…")
        self.save_template_btn.setToolTip("Save the current image's cuts as a reusable template")
        self.apply_template_btn = QPushButton("Apply")
        self.apply_template_btn.setToolTip("Replace this image's cuts with the selected template")
        self.delete_template_btn = QPushButton("Delete")
        self.delete_template_btn.setToolTip("Delete the selected template")
        btn_row.addWidget(self.save_template_btn)
        btn_row.addWidget(self.apply_template_btn)
        btn_row.addWidget(self.delete_template_btn)
        vbox.addLayout(btn_row)

        self.auto_apply_check = QCheckBox("Auto-apply to new files")
        self.auto_apply_check.setToolTip(
            "When a newly loaded file has no cuts, apply the selected template to it automatically."
        )
        vbox.addWidget(self.auto_apply_check)

        group.setLayout(vbox)
        self._update_template_buttons_enabled()
        return group

    def _on_apply_template_clicked(self) -> None:
        name = self.selected_template()
        if name:
            self.apply_template_clicked.emit(name)

    def _on_delete_template_clicked(self) -> None:
        name = self.selected_template()
        if name:
            self.delete_template_clicked.emit(name)

    def _on_template_combo_changed(self, _index: int) -> None:
        self._update_template_buttons_enabled()
        self.template_selected.emit(self.selected_template() or "")

    def _update_template_buttons_enabled(self) -> None:
        has_selection = self.selected_template() is not None
        self.apply_template_btn.setEnabled(has_selection)
        self.delete_template_btn.setEnabled(has_selection)

    def set_templates(self, names, active: str | None = None) -> None:
        """Populate the template dropdown (signals suppressed) and select ``active``."""
        block = self.template_combo.blockSignals(True)
        self.template_combo.clear()
        for name in names:
            self.template_combo.addItem(name)
        if active is not None:
            idx = self.template_combo.findText(active)
            if idx >= 0:
                self.template_combo.setCurrentIndex(idx)
        self.template_combo.blockSignals(block)
        self._update_template_buttons_enabled()

    def selected_template(self) -> str | None:
        """The currently selected template name, or ``None`` if the list is empty."""
        text = self.template_combo.currentText()
        return text if text else None

    def set_auto_apply(self, checked: bool) -> None:
        block = self.auto_apply_check.blockSignals(True)
        self.auto_apply_check.setChecked(checked)
        self.auto_apply_check.blockSignals(block)

    def get_auto_apply(self) -> bool:
        return self.auto_apply_check.isChecked()

    def _on_units_toggled(self, _checked: bool) -> None:
        """Emit the current units whenever the toggle changes."""
        self.units_changed.emit(self.get_units())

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
        self._sync_delete_all_enabled()

    def remove_current_cut(self):
        """Remove the currently selected cut from the list."""
        row = self.cuts_list.currentRow()
        if row >= 0:
            self.cuts_list.takeItem(row)
        self._sync_delete_all_enabled()

    def clear_cuts_list(self):
        """Clear all cuts from the list."""
        self.cuts_list.clear()
        self._sync_delete_all_enabled()

    def _sync_delete_all_enabled(self):
        """Enable Delete All only when at least one cut exists."""
        self.delete_all_cuts_btn.setEnabled(self.cuts_list.count() > 0)

    def set_autocut_mode(self, active: bool) -> None:
        """Set the Autocut-mode button state without emitting ``autocut_mode_toggled``."""
        block = self.autocut_mode_btn.blockSignals(True)
        self.autocut_mode_btn.setChecked(active)
        self.autocut_mode_btn.blockSignals(block)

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

    def get_units(self) -> str:
        """Return the active unit mode: ``"hkl"`` or ``"pixels"``."""
        return "hkl" if self.units_hkl_radio.isChecked() else "pixels"

    def set_units(self, mode: str, bin_value: float, step_value: float) -> None:
        """Set the unit mode + values programmatically (no ``units_changed`` emit)."""
        for radio in (self.units_pixels_radio, self.units_hkl_radio):
            radio.blockSignals(True)
        target = self.units_hkl_radio if mode == "hkl" else self.units_pixels_radio
        target.setChecked(True)
        for radio in (self.units_pixels_radio, self.units_hkl_radio):
            radio.blockSignals(False)
        self.apply_unit_mode(mode, bin_value, step_value)

    def set_hkl_available(self, available: bool) -> None:
        """Enable/disable the HKL unit option based on calibration availability."""
        self.units_hkl_radio.setEnabled(available)
        if not available and self.units_hkl_radio.isChecked():
            block = self.units_pixels_radio.blockSignals(True)
            self.units_pixels_radio.setChecked(True)
            self.units_pixels_radio.blockSignals(block)
            self.apply_unit_mode("pixels", self.bin_size_spin.value(), self.step_size_spin.value())

    def apply_unit_mode(self, mode: str, bin_value: float, step_value: float) -> None:
        """Reconfigure the bin/step spinboxes for ``mode`` and set converted values.

        Signals are suppressed so callers can recompute the active cut once
        afterwards rather than on every field mutation.
        """
        if mode == "hkl":
            # r.l.u. steps can be very small on fine reciprocal maps, so keep 6
            # decimals to avoid losing precision when converting to/from pixels.
            suffix, decimals, single_step, minv, maxv = " r.l.u.", 6, 0.0001, 0.000001, 100.0
        else:
            suffix, decimals, single_step, minv, maxv = " px", 2, 0.1, 0.1, 1000.0
        for spin, value in ((self.bin_size_spin, bin_value), (self.step_size_spin, step_value)):
            block = spin.blockSignals(True)
            spin.setDecimals(decimals)
            spin.setRange(minv, maxv)
            spin.setSingleStep(single_step)
            spin.setSuffix(suffix)
            spin.setValue(value)
            spin.blockSignals(block)
        self.endpoints_group.setVisible(mode == "hkl")

    def set_endpoint_fields(self, start_hkl, end_hkl) -> None:
        """Display the given Start/End HKL triples (signals suppressed)."""
        for spins, hkl in ((self.start_hkl_spins, start_hkl), (self.end_hkl_spins, end_hkl)):
            for spin, value in zip(spins, hkl):
                block = spin.blockSignals(True)
                spin.setValue(float(value))
                spin.blockSignals(block)

    def get_endpoint_fields(self):
        """Return the entered ``((Hs, Ks, Ls), (He, Ke, Le))`` endpoints."""
        start = tuple(spin.value() for spin in self.start_hkl_spins)
        end = tuple(spin.value() for spin in self.end_hkl_spins)
        return start, end

    def set_endpoints_enabled(self, enabled: bool) -> None:
        """Enable the endpoint entry fields (disabled when no active cut)."""
        self.apply_endpoints_btn.setEnabled(enabled)
        for spin in (*self.start_hkl_spins, *self.end_hkl_spins):
            spin.setEnabled(enabled)

    def set_axis_lock_labels(self, x_label=None, y_label=None) -> None:
        """Relabel the Fix Horizontal/Vertical buttons with their HKL directions."""
        if x_label:
            self.fix_horizontal_btn.setText(f"Fix Horizontal → {x_label}")
        else:
            self.fix_horizontal_btn.setText("Fix Horizontal")
        if y_label:
            self.fix_vertical_btn.setText(f"Fix Vertical → {y_label}")
        else:
            self.fix_vertical_btn.setText("Fix Vertical")

    def set_cut_active(self, active: bool):
        """Enable or disable cut creation mode."""
        self.make_cut_btn.setChecked(active) if hasattr(self.make_cut_btn, 'setChecked') else None

    def _create_constraint_controls(self):
        """Four mutually-exclusive orientation locks for the active cut."""
        layout = QVBoxLayout()
        layout.setContentsMargins(6, 4, 6, 4)
        layout.setSpacing(4)

        axis_row = QHBoxLayout()
        self.fix_horizontal_btn = QPushButton("Fix Horizontal")
        self.fix_horizontal_btn.setCheckable(True)
        self.fix_vertical_btn = QPushButton("Fix Vertical")
        self.fix_vertical_btn.setCheckable(True)
        axis_row.addWidget(self.fix_horizontal_btn)
        axis_row.addWidget(self.fix_vertical_btn)

        lt_row = QHBoxLayout()
        self.fix_longitudinal_btn = QPushButton("Longitudinal (L)")
        self.fix_longitudinal_btn.setCheckable(True)
        self.fix_longitudinal_btn.setToolTip(
            "Orient the cut radially toward the reciprocal origin (0,0,0), projected "
            "into the slice plane. Approximate for slices that don't contain the origin."
        )
        self.fix_transverse_btn = QPushButton("Transverse (T)")
        self.fix_transverse_btn.setCheckable(True)
        self.fix_transverse_btn.setToolTip(
            "Orient the cut perpendicular to the radial (longitudinal) direction, "
            "within the slice plane."
        )
        lt_row.addWidget(self.fix_longitudinal_btn)
        lt_row.addWidget(self.fix_transverse_btn)

        uv_row = QHBoxLayout()
        self.fix_u_btn = QPushButton("U")
        self.fix_u_btn.setCheckable(True)
        self.fix_u_btn.setToolTip(
            "Orient the cut along in-plane crystal axis U (a lattice row); the "
            "integration box bins across the conjugate axis V (oblique for "
            "non-orthogonal cells). Needs HKL calibration."
        )
        self.fix_v_btn = QPushButton("V")
        self.fix_v_btn.setCheckable(True)
        self.fix_v_btn.setToolTip(
            "Orient the cut along in-plane crystal axis V (a lattice row); the "
            "integration box bins across the conjugate axis U (oblique for "
            "non-orthogonal cells). Needs HKL calibration."
        )
        uv_row.addWidget(self.fix_u_btn)
        uv_row.addWidget(self.fix_v_btn)

        layout.addLayout(axis_row)
        layout.addLayout(lt_row)
        layout.addLayout(uv_row)

        self._orientation_btns = {
            "horizontal": self.fix_horizontal_btn,
            "vertical": self.fix_vertical_btn,
            "longitudinal": self.fix_longitudinal_btn,
            "transverse": self.fix_transverse_btn,
            "u": self.fix_u_btn,
            "v": self.fix_v_btn,
        }
        self._orientation_signals = {
            "horizontal": self.fix_horizontal_changed,
            "vertical": self.fix_vertical_changed,
            "longitudinal": self.fix_longitudinal_changed,
            "transverse": self.fix_transverse_changed,
            "u": self.fix_u_changed,
            "v": self.fix_v_changed,
        }
        return layout

    def _create_visualization_controls(self):
        layout = QHBoxLayout()
        layout.setContentsMargins(6, 4, 6, 4)
        layout.setSpacing(4)
        self.show_boxes_check = QCheckBox("Show Integration Boxes")
        self.show_boxes_check.setToolTip("Toggle visualization of integration bins along the cut")
        layout.addWidget(self.show_boxes_check)
        layout.addStretch()
        return layout

    def _on_orientation_toggled(self, name: str, checked: bool) -> None:
        """Enforce single-orientation exclusivity, then emit the matching signal."""
        if checked:
            for other, btn in self._orientation_btns.items():
                if other != name and btn.isChecked():
                    block = btn.blockSignals(True)
                    btn.setChecked(False)
                    btn.blockSignals(block)
        self._orientation_signals[name].emit(checked)

    def set_lt_available(self, available: bool) -> None:
        """Enable the longitudinal/transverse locks (need HKL calibration)."""
        for btn in (self.fix_longitudinal_btn, self.fix_transverse_btn):
            if not available and btn.isChecked():
                block = btn.blockSignals(True)
                btn.setChecked(False)
                btn.blockSignals(block)
            btn.setEnabled(available)

    def set_uv_available(self, available: bool) -> None:
        """Enable the U/V crystal-axis locks (need HKL calibration + fixed index)."""
        for btn in (self.fix_u_btn, self.fix_v_btn):
            if not available and btn.isChecked():
                block = btn.blockSignals(True)
                btn.setChecked(False)
                btn.blockSignals(block)
            btn.setEnabled(available)

    def set_uv_labels(self, u_label=None, v_label=None) -> None:
        """Relabel the U/V buttons with their crystal-axis Miller directions."""
        self.fix_u_btn.setText(f"U: {u_label}" if u_label else "U")
        self.fix_v_btn.setText(f"V: {v_label}" if v_label else "V")

    def set_orientation_checked(self, name) -> None:
        """Programmatically set the active orientation (``None`` clears all)."""
        for key, btn in self._orientation_btns.items():
            block = btn.blockSignals(True)
            btn.setChecked(key == name)
            btn.blockSignals(block)

    # Backward-compatible wrappers used by the main window.
    def set_horizontal_checked(self, checked: bool) -> None:
        self.set_orientation_checked("horizontal" if checked else None)

    def set_vertical_checked(self, checked: bool) -> None:
        self.set_orientation_checked("vertical" if checked else None)

    def set_longitudinal_checked(self, checked: bool) -> None:
        self.set_orientation_checked("longitudinal" if checked else None)

    def set_transverse_checked(self, checked: bool) -> None:
        self.set_orientation_checked("transverse" if checked else None)

    def set_show_boxes_checked(self, checked: bool) -> None:
        block = self.show_boxes_check.blockSignals(True)
        self.show_boxes_check.setChecked(checked)
        self.show_boxes_check.blockSignals(block)
