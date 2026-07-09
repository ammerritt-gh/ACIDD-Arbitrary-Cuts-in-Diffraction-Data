"""Preferences dialog for ACIDD.

Edits an :class:`~acidd.session.AppConfig`: which Peak Report columns are shown,
and the default units / bin (width) / step for newly created cuts. The dialog is a
pure editor -- it reads a config in and returns a new one out; persistence and
application live in the main window.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QGroupBox, QLabel,
    QCheckBox, QRadioButton, QButtonGroup, QDoubleSpinBox, QDialogButtonBox,
    QLineEdit, QPushButton, QFileDialog,
)

from acidd.session import AppConfig
from acidd.views.peak_report_dock import PeakReportDock
from acidd.views.cut_direction_diagram import make_cut_direction_diagram


class SettingsDialog(QDialog):
    """Modal editor for :class:`AppConfig`. Call :meth:`result_config` after ``exec()``."""

    def __init__(self, config: AppConfig, hkl_available: bool, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Preferences")
        self.setModal(True)

        layout = QVBoxLayout(self)

        # --- Peak Report columns ------------------------------------------------
        cols_group = QGroupBox("Peak Report columns")
        cols_grid = QGridLayout(cols_group)
        self._col_checks: dict[str, QCheckBox] = {}
        visible = set(config.report_columns)
        for i, (header, key) in enumerate(PeakReportDock.ALL_COLUMNS):
            cb = QCheckBox(header)
            cb.setChecked(key in visible)
            # The identifier columns must always be present; keep them checked+locked.
            if key in ("num", "name"):
                cb.setChecked(True)
                cb.setEnabled(False)
            self._col_checks[key] = cb
            cols_grid.addWidget(cb, i // 2, i % 2)
        layout.addWidget(cols_group)

        # --- New-cut defaults ---------------------------------------------------
        defaults_group = QGroupBox("New cut defaults")
        defaults_row = QHBoxLayout(defaults_group)
        form = QVBoxLayout()

        units_row = QHBoxLayout()
        units_row.addWidget(QLabel("Units:"))
        self.units_pixels_radio = QRadioButton("Pixels")
        self.units_hkl_radio = QRadioButton("HKL (r.l.u.)")
        self.units_hkl_radio.setEnabled(hkl_available)
        if not hkl_available:
            self.units_hkl_radio.setToolTip("Requires an HKL-calibrated (unwarp) image.")
        group = QButtonGroup(self)
        group.addButton(self.units_pixels_radio)
        group.addButton(self.units_hkl_radio)
        units_row.addWidget(self.units_pixels_radio)
        units_row.addWidget(self.units_hkl_radio)
        units_row.addStretch()
        form.addLayout(units_row)

        width_row = QHBoxLayout()
        width_row.addWidget(QLabel("Cut width (⊥):"))
        self.bin_spin = QDoubleSpinBox()
        width_row.addWidget(self.bin_spin)
        width_row.addStretch()
        form.addLayout(width_row)

        step_row = QHBoxLayout()
        step_row.addWidget(QLabel("Step along cut (∥):"))
        self.step_spin = QDoubleSpinBox()
        step_row.addWidget(self.step_spin)
        step_row.addStretch()
        form.addLayout(step_row)

        # Per-mode width/step values; toggling units swaps which pair the spinboxes
        # show (and reconfigures suffix/decimals/range to match the mode).
        self._vals = {
            "pixels": [config.default_bin_px, config.default_step_px],
            "hkl": [config.default_bin_hkl, config.default_step_hkl],
        }
        start_mode = "hkl" if (config.default_cut_units == "hkl" and hkl_available) else "pixels"
        self._active_mode = start_mode
        self._loading = True
        (self.units_hkl_radio if start_mode == "hkl" else self.units_pixels_radio).setChecked(True)
        self._loading = False
        self.units_pixels_radio.toggled.connect(self._on_units_toggled)
        self._load_mode(start_mode)

        defaults_row.addLayout(form)
        defaults_row.addStretch()
        defaults_row.addWidget(make_cut_direction_diagram(), 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(defaults_group)

        # --- Default folders ----------------------------------------------------
        # Where the import (.img) and export (CSV) file dialogs open by default.
        # Left blank, the app falls back to the active file's folder and updates
        # these to wherever the user last browsed.
        folders_group = QGroupBox("Default folders")
        folders_grid = QGridLayout(folders_group)
        self.import_dir_edit = self._add_folder_row(
            folders_grid, 0, "Import (.img):", config.last_import_dir,
            "Select Default Import Folder")
        self.export_dir_edit = self._add_folder_row(
            folders_grid, 1, "Export (CSV):", config.last_export_dir,
            "Select Default Export Folder")
        folders_grid.setColumnStretch(1, 1)
        layout.addWidget(folders_group)

        # --- Split Peaks --------------------------------------------------------
        split_group = QGroupBox("Split Peaks")
        split_layout = QVBoxLayout(split_group)
        self.confirm_split_check = QCheckBox("Confirm each peak when splitting")
        self.confirm_split_check.setChecked(config.confirm_split_peaks)
        self.confirm_split_check.setToolTip(
            "Show an accept/deny dialog for each detected peak. "
            "The dialog's “Always accept” button turns this off.")
        split_layout.addWidget(self.confirm_split_check)
        layout.addWidget(split_group)

        # --- OK / Cancel --------------------------------------------------------
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _add_folder_row(self, grid, row: int, label: str, value: str,
                        caption: str) -> QLineEdit:
        """Add a label + read-write path field + Browse button to ``grid`` at ``row``."""
        grid.addWidget(QLabel(label), row, 0)
        edit = QLineEdit(value or "")
        edit.setPlaceholderText("(use the active file's folder)")
        grid.addWidget(edit, row, 1)
        browse = QPushButton("Browse…")
        browse.setAutoDefault(False)
        browse.clicked.connect(
            lambda _=False, e=edit, c=caption: self._browse_folder(e, c))
        grid.addWidget(browse, row, 2)
        return edit

    def _browse_folder(self, edit: QLineEdit, caption: str) -> None:
        chosen = QFileDialog.getExistingDirectory(self, caption, edit.text())
        if chosen:
            edit.setText(chosen)

    # Spinbox config per mode: (suffix, decimals, single_step, min, max) -- mirrors
    # CutsDock.apply_unit_mode so the dialog shows the same units the dock will.
    _MODE_SPIN = {
        "pixels": (" px", 2, 0.1, 0.1, 1000.0),
        "hkl": (" r.l.u.", 6, 0.0001, 0.000001, 100.0),
    }

    def _load_mode(self, mode: str) -> None:
        """Reconfigure the width/step spinboxes for ``mode`` and load its stored pair."""
        suffix, decimals, single_step, minv, maxv = self._MODE_SPIN[mode]
        for spin, value in ((self.bin_spin, self._vals[mode][0]),
                            (self.step_spin, self._vals[mode][1])):
            block = spin.blockSignals(True)
            spin.setDecimals(decimals)
            spin.setRange(minv, maxv)
            spin.setSingleStep(single_step)
            spin.setSuffix(suffix)
            spin.setValue(value)
            spin.blockSignals(block)
        self._active_mode = mode

    def _stash_current(self) -> None:
        """Save the live spinbox values back into the active mode's stored pair."""
        self._vals[self._active_mode] = [self.bin_spin.value(), self.step_spin.value()]

    def _on_units_toggled(self, pixels_checked: bool) -> None:
        if self._loading:
            return
        new_mode = "pixels" if pixels_checked else "hkl"
        if new_mode == self._active_mode:
            return
        self._stash_current()
        self._load_mode(new_mode)

    def result_config(self) -> AppConfig:
        """Read the widgets back into a fresh :class:`AppConfig` (call after Accept)."""
        self._stash_current()  # capture the currently displayed mode's edits
        columns = [
            key for (_, key) in PeakReportDock.ALL_COLUMNS
            if self._col_checks[key].isChecked()
        ]
        return AppConfig(
            report_columns=columns,
            default_cut_units="hkl" if self.units_hkl_radio.isChecked() else "pixels",
            default_bin_px=self._vals["pixels"][0],
            default_step_px=self._vals["pixels"][1],
            default_bin_hkl=self._vals["hkl"][0],
            default_step_hkl=self._vals["hkl"][1],
            last_import_dir=self.import_dir_edit.text().strip(),
            last_export_dir=self.export_dir_edit.text().strip(),
            confirm_split_peaks=self.confirm_split_check.isChecked(),
        )
