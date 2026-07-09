#!/usr/bin/env python3
"""PySide6-based GUI launcher for the ACIDD ImgReader using QDockWidget."""

from __future__ import annotations

import os
import sys
import csv
from contextlib import contextmanager
import numpy as np
import pyqtgraph as pg
from typing import Any, Callable

from PySide6.QtWidgets import (
    QApplication, QMainWindow, QDockWidget, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QSlider, QLineEdit, QRadioButton, QButtonGroup,
    QTextEdit, QFileDialog, QMessageBox, QGroupBox, QFrame, QScrollArea, QMenuBar, QMenu,
    QGraphicsLineItem, QGraphicsRectItem, QGraphicsItem, QAbstractSpinBox, QListWidgetItem,
    QInputDialog, QDialog
)
from PySide6.QtCore import Qt, QTimer, QRectF, QPointF
from PySide6.QtGui import QPixmap, QImage, QAction, QWheelEvent, QPen, QColor, QBrush, QShortcut, QKeySequence, QCursor

from acidd import ImgReader
from acidd.view_model import ImgReaderViewModel
from acidd.session import AppConfig, Session, load_session, save_session
from acidd.cut_template import capture_template, apply_template
from acidd.peak_fit import (
    fit_pseudo_voigt,
    find_profile_peaks,
    peak_stands_out,
    pseudo_voigt_area,
    PeakFit,
)
from acidd.peak_find_2d import snap_to_local_max, find_peak_2d
from acidd.integrate_area import disk_sum, shell_means, expand_radius
from acidd.views.file_dock import create_file_dock
from acidd.views.plot_dock import create_plot_dock
from acidd.views.view_controls_dock import create_view_controls_dock
from acidd.views.cuts_dock import CutsDock
from acidd.views.areas_dock import AreasDock
from acidd.views.draggable_marker import DraggableMarker
from acidd.views.cut_profile_dock import CutProfileDock
from acidd.views.peak_report_dock import PeakReportDock
from acidd.views.settings_dialog import SettingsDialog
from acidd.views.peak_confirm_dialog import PeakConfirmDialog
from acidd.views.draggable_cut_line import DraggableCutLine


class SelectableCutOverlayLine(pg.PlotCurveItem):
    """Plot curve that notifies when clicked so cuts can be selected from the view."""

    def __init__(self, cut_index: int, on_clicked: Callable[[int], None], **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self._cut_index = cut_index
        self._on_clicked = on_clicked
        self.setAcceptedMouseButtons(Qt.MouseButton.LeftButton)
        # Widen the clickable band beyond pyqtgraph's 8 px default so a near-click
        # still grabs the cut; the wider mouseShape also drives the hover region.
        self.setClickable(True, width=14)
        # Hand cursor on hover signals "click selects this cut", matching the
        # OpenHandCursor an already-selected cut's DraggableCutLine shows.
        self.setCursor(QCursor(Qt.CursorShape.OpenHandCursor))

    def mouseClickEvent(self, event) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            if self._on_clicked is not None:
                self._on_clicked(self._cut_index)
            event.accept()
            return
        super().mouseClickEvent(event)


class ImgReaderApp(QMainWindow):
    """PySide6 interface providing image preview and hover-based pixel data."""

    MAX_DISPLAY_WIDTH = 900
    MAX_DISPLAY_HEIGHT = 700
    INTENSITY_MAX_VALUE = 10.0

    # Auto-center: recenter a cut on the fitted peak and trim to this half-width
    # (in FWHM); 3.0 -> ~6x FWHM total (peak core + background shoulders).
    AUTO_CENTER_HALF_FWHM = 3.0
    AUTO_CENTER_MIN_POINTS = 6
    # L/T lock: within this pixel radius of the in-plane reciprocal origin the
    # radial/transverse direction is undefined (and flips wildly), so orientation
    # locking is suppressed and the cut is left as translated/resized.
    LT_ORIGIN_GUARD_PX = 3.0
    # Autocut click-mode: initial probe half-length (pixels) of the X/Y cuts placed
    # through a click before they are fit and trimmed to ~6x FWHM.
    AUTOCUT_PROBE_HALF_LEN = 25.0
    # Autocut click-mode: on click, snap to the brightest pixel within this radius
    # (pixels) so a near-click still seeds the 2-D peak walk on the peak.
    AUTOCUT_SNAP_RADIUS = 5
    # Integrate-area mode: upper bound (pixels) on how far a circle is grown while
    # searching for the background-flattening radius (clamped to the image edges).
    AREA_MAX_RADIUS = 80
    # Background annulus thickness (pixels) sampled just outside the circle when a
    # user drags/resizes an area ROI (live recompute, no re-expansion).
    AREA_BG_RING = 4
    # Overlay fade: inactive cuts/areas normally render clearly; while a new cut/area
    # is being placed they dim uniformly so they don't clutter the placement, then pop
    # back. Both apply to the line, markers, and label together.
    NORMAL_OVERLAY_OPACITY = 0.85
    DIMMED_OVERLAY_OPACITY = 0.3
    # Bin viz: draw individual integration boxes only while each is at least this many
    # screen pixels long; below it a single swath outline is shown instead of a smear.
    MIN_BIN_SCREEN_PX = 5.0
    # Bin viz: debounce (ms) for redrawing bins on pan/zoom so rapid view changes
    # don't thrash the renderer.
    BINS_REDRAW_DEBOUNCE_MS = 40

    # UI elements populated by dock factory helpers
    image_view: Any
    plot_item: Any
    image_item: Any
    cursor_label: QLabel
    zoom_label: QLabel
    status_label: QLabel
    low_slider: QSlider
    high_slider: QSlider
    low_entry: QLineEdit
    high_entry: QLineEdit
    low_label: QLabel
    high_label: QLabel
    linear_radio: QRadioButton

    def __init__(self) -> None:
        super().__init__()
        
        self.setWindowTitle("ACIDD Img Reader")
        self.setGeometry(100, 100, 1200, 900)
        self.setMinimumSize(800, 700)
        
        # ViewModel holds reader and presentation state
        self.vm = ImgReaderViewModel()
        self.current_filepath: str | None = None
        self._slider_update_in_progress = False

        # Session persistence state.
        # Cuts for files that are not currently active, keyed by absolute path.
        self._file_cuts: dict[str, list[dict]] = {}
        # Integrated-area circles for non-active files, keyed by absolute path.
        self._file_areas: dict[str, list[dict]] = {}
        # Cut templates: name -> list of portable template-cut dicts.
        self._templates: dict[str, list[dict]] = {}
        self._active_template: str | None = None
        self._auto_apply_template = False
        # User preferences (report columns, new-cut defaults); restored from session.
        self.app_config = AppConfig()
        # Debounced autosave so rapid edits (drags, spinbox spins) coalesce.
        self._session_save_timer = QTimer(self)
        self._session_save_timer.setSingleShot(True)
        self._session_save_timer.setInterval(500)
        self._session_save_timer.timeout.connect(self._save_session_now)
        # Suppress autosave while programmatically restoring the session.
        self._restoring_session = False

        # Cut state
        self.cut_mode_active = False
        self.autocut_mode_active = False  # click-to-drop perpendicular X/Y cuts
        self.cut_markers: list[DraggableMarker] = []  # List of active marker items
        self.cut_line: DraggableCutLine | None = None  # Line connecting the markers
        self.current_cut_coords = None  # (x1, y1, x2, y2) in view coordinates
        self.current_cut_image_coords = None  # (x1, y1, x2, y2) in image pixel space
        self.preview_line = None  # Temporary preview line while placing markers
        self.active_cut_index = -1
        self.fix_horizontal = False
        self.fix_vertical = False
        self.fix_longitudinal = False
        self.fix_transverse = False
        self.fix_u = False
        self.fix_v = False
        # Fixed centre pivot captured at the start of an L/T endpoint drag, so the
        # cut resizes symmetrically about it instead of rotating one end freely.
        self._lt_resize_pivot: tuple[float, float] | None = None
        self._suppress_marker_callback = False
        self._crosshair_box_item = None
        self._crosshair_h_line = None
        self._crosshair_v_line = None
        self._crosshair_pen = QPen(QColor(0, 220, 160))
        self._crosshair_pen.setWidthF(1.2)
        self._crosshair_pen.setCosmetic(True)
        self.cut_overlays: list[dict[str, pg.GraphicsObject | None]] = []
        self._cut_shortcuts: list[QShortcut] = []
        # Center 'X' marker on the active cut's midpoint (created lazily, follows drags).
        self.cut_center_marker: pg.ScatterPlotItem | None = None
        # Bin viz: single cached curve item + its source geometry, redrawn on view change.
        self._cut_boxes_item: pg.PlotCurveItem | None = None
        self._cut_box_geom: tuple | None = None
        self._bins_redraw_timer: QTimer | None = None

        # Integrated-area (2-D circle) state.
        self.area_mode_active = False       # click-to-drop an integration circle
        self.active_area_index = -1
        self.active_area_roi: pg.CircleROI | None = None
        self.area_overlays: list[dict[str, pg.GraphicsObject | None]] = []
        self._suppress_area_roi_callback = False
        
        # No central widget: all content lives in docks. A visible central widget
        # would claim QMainWindow's stretch priority and leave a dead gap beside
        # the image when maximized, so collapse it to zero size.
        central_widget = QWidget()
        central_widget.setMaximumSize(0, 0)
        self.setCentralWidget(central_widget)
        
        # Create dock widgets (store references)
        self.file_dock = create_file_dock(self)
        self.plot_dock = create_plot_dock(self)
        self.view_controls_dock = create_view_controls_dock(self)
        self.cuts_dock = CutsDock(self)
        self.areas_dock = AreasDock(self)
        self.cut_profile_dock = CutProfileDock(self)
        self.peak_report_dock = PeakReportDock(self)
        self.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, self.cut_profile_dock)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.cuts_dock)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.areas_dock)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.peak_report_dock)
        self.peak_report_dock.export_csv_clicked.connect(self._on_export_report_csv)
        self.peak_report_dock.rename_requested.connect(self._on_report_rename_requested)
        self.image_view.getView().sigRangeChanged.connect(self._on_view_range_changed)
        self._dock_widgets = [
            self.file_dock,
            self.plot_dock,
            self.view_controls_dock,
            self.cuts_dock,
            self.areas_dock,
            self.cut_profile_dock,
            self.peak_report_dock,
        ]
        self._install_dock_window_hooks()

        # Cap the side columns so surplus width on maximize flows to the center
        # Image Display instead of the Cuts/Files docks (which otherwise expand to
        # grab it). Generous caps still leave room to drag the panels wider.
        for dock in (self.file_dock, self.view_controls_dock):
            dock.setMaximumWidth(300)
        for dock in (self.cuts_dock, self.areas_dock):
            dock.setMaximumWidth(380)

        # Prefer the plot dock to be the prominent central area: arrange docks
        try:
            self.splitDockWidget(self.file_dock, self.plot_dock, Qt.Orientation.Horizontal)
            self.splitDockWidget(self.file_dock, self.view_controls_dock, Qt.Orientation.Vertical)
            self.splitDockWidget(self.plot_dock, self.cut_profile_dock, Qt.Orientation.Vertical)
            self.tabifyDockWidget(self.cuts_dock, self.areas_dock)
            self.tabifyDockWidget(self.cuts_dock, self.peak_report_dock)
            self.cuts_dock.raise_()
            # Narrow left (Files/View Controls) and right (Cuts) columns so the
            # center Image Display keeps the bulk of the width.
            left_w, right_w = 210, 300
            self.resizeDocks(
                [self.file_dock, self.plot_dock, self.cuts_dock],
                [left_w, max(500, self.width() - left_w - right_w), right_w],
                Qt.Orientation.Horizontal,
            )
            # Keep View Controls compact; give Files the rest of the left column.
            self.resizeDocks(
                [self.file_dock, self.view_controls_dock],
                [max(300, self.height() - 200), 200],
                Qt.Orientation.Vertical,
            )
            # Cut Profile sits beneath the dominant image with enough height to
            # read the curve; the image still keeps the majority of the height.
            self.resizeDocks(
                [self.plot_dock, self.cut_profile_dock],
                [max(400, self.height() - 220), 220],
                Qt.Orientation.Vertical,
            )
        except Exception:
            # Some platforms or Qt versions may not allow resizeDocks at this point; ignore failure
            pass

        self._initial_dock_state = self.saveState()

        # Set initial dock layout
        self.setCorner(Qt.Corner.TopLeftCorner, Qt.DockWidgetArea.LeftDockWidgetArea)
        self.setCorner(Qt.Corner.BottomLeftCorner, Qt.DockWidgetArea.LeftDockWidgetArea)
        
        # Wire up cuts dock signals
        self._connect_cuts_signals()
        self._connect_areas_signals()
        
        # Create menu bar for restoring docks
        self._create_menu_bar()
        self._register_shortcuts()

        # Restore the previous session on the next event-loop tick, once the docks
        # and image view are fully realized (overlay positions need a valid view).
        QTimer.singleShot(0, self._restore_session)

    def _connect_cuts_signals(self) -> None:
        """Connect signals from the cuts dock."""
        self.cuts_dock.make_cut_clicked.connect(self._on_make_cut_clicked)
        self.cuts_dock.auto_center_clicked.connect(self._on_auto_center_clicked)
        self.cuts_dock.fit_cut_clicked.connect(self._on_fit_cut_clicked)
        self.cuts_dock.split_peaks_clicked.connect(self._on_split_peaks_clicked)
        self.cuts_dock.autocut_mode_toggled.connect(self._on_autocut_mode_toggled)
        self.cuts_dock.delete_cut_clicked.connect(self._on_delete_cut_clicked)
        self.cuts_dock.delete_all_cuts_clicked.connect(self._on_delete_all_cuts_clicked)
        self.cuts_dock.bin_size_changed.connect(self._on_bin_size_changed)
        self.cuts_dock.step_size_changed.connect(self._on_step_size_changed)
        self.cuts_dock.cut_selected.connect(self._on_cut_selected)
        self.cuts_dock.rename_cut_requested.connect(self._on_rename_cut_requested)
        self.cuts_dock.fix_horizontal_changed.connect(self._on_fix_horizontal_changed)
        self.cuts_dock.fix_vertical_changed.connect(self._on_fix_vertical_changed)
        self.cuts_dock.fix_longitudinal_changed.connect(self._on_fix_longitudinal_changed)
        self.cuts_dock.fix_transverse_changed.connect(self._on_fix_transverse_changed)
        self.cuts_dock.fix_u_changed.connect(self._on_fix_u_changed)
        self.cuts_dock.fix_v_changed.connect(self._on_fix_v_changed)
        self.cuts_dock.units_changed.connect(self._on_units_changed)
        self.cuts_dock.apply_hkl_endpoints.connect(self._on_apply_hkl_endpoints)
        self.cuts_dock.save_template_clicked.connect(self._on_save_template_clicked)
        self.cuts_dock.apply_template_clicked.connect(self._on_apply_template_clicked)
        self.cuts_dock.delete_template_clicked.connect(self._on_delete_template_clicked)
        self.cuts_dock.template_selected.connect(self._on_template_selected)
        self.cuts_dock.auto_apply_toggled.connect(self._on_auto_apply_toggled)

    def _connect_areas_signals(self) -> None:
        """Connect signals from the integrated-areas dock."""
        self.areas_dock.area_mode_toggled.connect(self._on_area_mode_toggled)
        self.areas_dock.area_selected.connect(self._on_area_selected)
        self.areas_dock.rename_area_requested.connect(self._on_rename_area_requested)
        self.areas_dock.delete_area_clicked.connect(self._on_delete_area_clicked)
        self.areas_dock.area_autocenter_clicked.connect(self._on_area_autocenter_clicked)
        self.areas_dock.area_trim_clicked.connect(self._on_area_trim_clicked)

    def _register_shortcuts(self) -> None:
        """Register hotkeys for deselecting and selecting cuts."""
        self._cut_shortcuts.clear()

        space_shortcut = QShortcut(QKeySequence(Qt.Key.Key_Space), self)
        space_shortcut.setContext(Qt.ShortcutContext.ApplicationShortcut)
        space_shortcut.activated.connect(self._handle_space_shortcut)
        self._cut_shortcuts.append(space_shortcut)

        for idx in range(9):
            key = Qt.Key.Key_1 + idx
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.setContext(Qt.ShortcutContext.ApplicationShortcut)
            shortcut.activated.connect(lambda *, i=idx: self._handle_cut_index_shortcut(i))
            self._cut_shortcuts.append(shortcut)

        toggle_shortcut = QShortcut(QKeySequence(Qt.Key.Key_C), self)
        toggle_shortcut.setContext(Qt.ShortcutContext.ApplicationShortcut)
        toggle_shortcut.activated.connect(self._handle_cut_toggle_shortcut)
        self._cut_shortcuts.append(toggle_shortcut)

    def _install_dock_window_hooks(self) -> None:
        for dock in self._dock_widgets:
            dock.topLevelChanged.connect(lambda floating, d=dock: self._configure_floating_dock(d, floating))
            self._configure_floating_dock(dock, dock.isFloating())

    def _configure_floating_dock(self, dock: QDockWidget, floating: bool) -> None:
        dock.setWindowFlag(Qt.WindowType.Tool, False)
        dock.setWindowFlag(Qt.WindowType.WindowCloseButtonHint, True)
        dock.setWindowFlag(Qt.WindowType.Window, floating)
        dock.setWindowFlag(Qt.WindowType.WindowMinimizeButtonHint, floating)
        dock.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint, floating)
        dock.show()

    def _handle_space_shortcut(self) -> None:
        if self._shortcut_focus_blocked():
            return
        self._clear_active_cut_selection()

    def _handle_cut_index_shortcut(self, index: int) -> None:
        if self._shortcut_focus_blocked():
            return
        self._select_cut_by_index(index)

    def _handle_cut_toggle_shortcut(self) -> None:
        if self._shortcut_focus_blocked():
            return
        self._on_make_cut_clicked()

    def _shortcut_focus_blocked(self) -> bool:
        focus = QApplication.focusWidget()
        return isinstance(focus, (QLineEdit, QTextEdit, QAbstractSpinBox))

    def _select_cut_by_index(self, index: int) -> None:
        if 0 <= index < self.cuts_dock.cuts_list.count():
            self.cuts_dock.cuts_list.setCurrentRow(index)

    def _on_cut_overlay_clicked(self, index: int) -> None:
        self._select_cut_by_index(index)

    def _bind_overlay_click(self, item: pg.GraphicsObject, index: int) -> None:
        item.setAcceptedMouseButtons(Qt.MouseButton.LeftButton)

        def handle(event) -> None:  # type: ignore[override]
            if event.button() == Qt.MouseButton.LeftButton:
                self._on_cut_overlay_clicked(index)
                event.accept()
            else:
                event.ignore()

        item.mousePressEvent = handle  # type: ignore[assignment]
    
    def _create_menu_bar(self) -> None:
        """Create menu bar with View menu for restoring docks."""
        menubar = self.menuBar()
        
        # View menu
        view_menu = menubar.addMenu("&View")
        
        # Add dock toggle actions
        view_menu.addAction(self.file_dock.toggleViewAction())
        view_menu.addAction(self.plot_dock.toggleViewAction())
        view_menu.addAction(self.view_controls_dock.toggleViewAction())
        view_menu.addAction(self.cut_profile_dock.toggleViewAction())
        view_menu.addAction(self.cuts_dock.toggleViewAction())
        view_menu.addAction(self.peak_report_dock.toggleViewAction())

        restore_layout_action = QAction("Restore Dock Layout", self)
        restore_layout_action.triggered.connect(self._restore_dock_layout)
        view_menu.addAction(restore_layout_action)

        toggle_fullscreen_action = QAction("Toggle Fullscreen", self)
        toggle_fullscreen_action.triggered.connect(self._toggle_fullscreen)
        view_menu.addAction(toggle_fullscreen_action)

        # Settings menu
        settings_menu = menubar.addMenu("&Settings")
        preferences_action = QAction("Preferences…", self)
        preferences_action.triggered.connect(self._open_settings_dialog)
        settings_menu.addAction(preferences_action)

    def _open_settings_dialog(self) -> None:
        """Open the preferences dialog; on Accept, store + apply + persist the config."""
        dlg = SettingsDialog(self.app_config, self.vm.has_hkl(), self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.app_config = dlg.result_config()
            self._apply_app_config()
            self._schedule_session_save()

    def _apply_app_config(self) -> None:
        """Push the current app config into the docks (report columns + new-cut defaults)."""
        cfg = self.app_config
        if getattr(self, 'peak_report_dock', None) is not None:
            self.peak_report_dock.set_visible_columns(cfg.report_columns)
            self._refresh_peak_report()
        # Seed the live cut defaults only when no cut is selected, so we don't stomp a
        # selected cut's restored units/bin/step. New cuts copy these live values.
        if getattr(self, 'cuts_dock', None) is not None and self.active_cut_index == -1:
            units = cfg.default_cut_units
            if units == 'hkl' and not self.vm.has_hkl():
                units = 'pixels'
            self.cuts_dock.set_units(units, cfg.bin_for(units), cfg.step_for(units))

    def _restore_dock_layout(self) -> None:
        try:
            self.restoreState(self._initial_dock_state)
        except Exception:
            # Fallback: ensure all docks are visible if state restoration fails
            for child in self.findChildren(QDockWidget):
                child.show()

    def _toggle_fullscreen(self) -> None:
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showMaximized()

    def keyPressEvent(self, event) -> None:  # type: ignore[override]
        key = event.key()
        if key == Qt.Key.Key_Space:
            if not self._shortcut_focus_blocked():
                self._handle_space_shortcut()
            event.accept()
            return

        if Qt.Key.Key_1 <= key <= Qt.Key.Key_9:
            if not self._shortcut_focus_blocked():
                index = key - Qt.Key.Key_1
                self._handle_cut_index_shortcut(index)
            event.accept()
            return

        if key in (Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Up, Qt.Key.Key_Down):
            if not self._shortcut_focus_blocked():
                dx = -1 if key == Qt.Key.Key_Left else (1 if key == Qt.Key.Key_Right else 0)
                dy = -1 if key == Qt.Key.Key_Up else (1 if key == Qt.Key.Key_Down else 0)
                self._nudge_active_cut(dx, dy)
            event.accept()
            return

        super().keyPressEvent(event)
    
    def _on_fix_horizontal_changed(self, checked: bool) -> None:
        self._apply_orientation("horizontal", checked)

    def _on_fix_vertical_changed(self, checked: bool) -> None:
        self._apply_orientation("vertical", checked)

    def _on_fix_longitudinal_changed(self, checked: bool) -> None:
        self._apply_orientation("longitudinal", checked)

    def _on_fix_transverse_changed(self, checked: bool) -> None:
        self._apply_orientation("transverse", checked)

    def _on_fix_u_changed(self, checked: bool) -> None:
        self._apply_orientation("u", checked)

    def _on_fix_v_changed(self, checked: bool) -> None:
        self._apply_orientation("v", checked)

    def _apply_orientation(self, name: str, checked: bool) -> None:
        """Set the active orientation lock (H/V/L/T/U/V are mutually exclusive)."""
        # The dock enforces button exclusivity; mirror that in the flags.
        self.fix_horizontal = name == "horizontal" and checked
        self.fix_vertical = name == "vertical" and checked
        self.fix_longitudinal = name == "longitudinal" and checked
        self.fix_transverse = name == "transverse" and checked
        self.fix_u = name == "u" and checked
        self.fix_v = name == "v" and checked

        if self.active_cut_index < 0:
            if checked:
                self.cuts_dock.set_orientation_checked(None)
            self.fix_horizontal = self.fix_vertical = False
            self.fix_longitudinal = self.fix_transverse = False
            self.fix_u = self.fix_v = False
            self.status_label.setText("Select or create a cut before locking its orientation.")
            return

        if checked and len(self.cut_markers) == 2:
            self._enforce_orientation()
            self._on_marker_moved(None)
            if self.fix_longitudinal or self.fix_transverse:
                self._report_lt_tilt()
        self._persist_active_cut_constraints()

    def _report_lt_tilt(self) -> None:
        """Show the L/T out-of-plane tilt so the approximation quality is visible."""
        geom = self.vm.get_slice_geometry()
        if geom is None or self.current_cut_coords is None:
            return
        x1, y1, x2, y2 = self.current_cut_coords
        _, _, tilt = geom.radial_transverse((x1 + x2) / 2.0, (y1 + y2) / 2.0)
        mode = "Longitudinal" if self.fix_longitudinal else "Transverse"
        self.status_label.setText(
            f"{mode} lock — radial direction is {tilt:.1f}° out of the slice plane."
        )
    
    def zoom_in(self) -> None:
        """Zoom in on the image."""
        self.vm.zoom_in()
        self._update_zoom_display()
    
    def zoom_out(self) -> None:
        """Zoom out on the image."""
        self.vm.zoom_out()
        self._update_zoom_display()
    
    def zoom_reset(self) -> None:
        """Reset zoom to 100%."""
        self.vm.zoom_reset()
        self._update_zoom_display()
    
    def _update_zoom_display(self) -> None:
        """Update the zoom label and apply zoom to PyQtGraph view."""
        self.zoom_label.setText(f"{int(self.vm.zoom_factor * 100)}%")
        # Apply zoom to the ImageView by scaling the view
        if hasattr(self, 'image_view'):
            self.image_view.getView().setRange(
                xRange=(0, self.vm.image_size[0] / self.vm.zoom_factor),
                yRange=(0, self.vm.image_size[1] / self.vm.zoom_factor),
                padding=0
            )
        
    def _load_path(self, filepath: str) -> bool:
        """Load ``filepath`` as the current image. Returns True on success."""
        try:
            # delegate to ViewModel
            self.vm.load_file(filepath)
            self.current_filepath = filepath
            data = self.vm.get_data()
            width, height = self.vm.image_size
            self.status_label.setText(
                f"Loaded file: {os.path.basename(filepath)} | Dimensions: {width} x {height} (width x height)"
            )
            # update UI controls from ViewModel state
            self._update_slider_values(self.vm.low_value, self.vm.high_value)
            self.low_slider.setEnabled(True)
            self.high_slider.setEnabled(True)
            self._update_canvas(data)
            self._update_slice_info_bar()
            self._refresh_hkl_ui()
            return True
        except Exception as exc:
            QMessageBox.critical(self, "Failed to load image", str(exc))
            if getattr(self, "reader", None):
                self.reader.close()
                self.reader = None
            self.current_filepath = None
            self.status_label.setText("Unable to load file. Please select another .img file.")
            return False

    def closeEvent(self, event) -> None:
        """Flush the session, then clean up and close the application."""
        try:
            self._session_save_timer.stop()
            self._save_session_now()
        except Exception:
            # A save failure must never block the app from closing.
            pass
        self.vm.close()
        event.accept()

    # ------------------------------------------------------------------
    # File workspace
    # ------------------------------------------------------------------
    @staticmethod
    def _normalize_path(path: str) -> str:
        """Canonical key for de-duplicating and matching file paths."""
        return os.path.normcase(os.path.abspath(path))

    def _workspace_paths(self) -> list[str]:
        """Return the workspace file paths in list order."""
        widget = self.file_list_widget
        return [
            widget.item(row).data(Qt.ItemDataRole.UserRole)
            for row in range(widget.count())
        ]

    def _add_workspace_item(self, path: str) -> QListWidgetItem:
        """Append a file row (basename shown, full path in UserRole/tooltip)."""
        item = QListWidgetItem(os.path.basename(path))
        item.setData(Qt.ItemDataRole.UserRole, path)
        item.setToolTip(path)
        if not os.path.exists(path):
            item.setForeground(QBrush(QColor(150, 150, 150)))
            item.setToolTip(f"{path}\n(missing)")
        self.file_list_widget.addItem(item)
        return item

    def _find_workspace_item(self, path: str) -> QListWidgetItem | None:
        key = self._normalize_path(path)
        for row in range(self.file_list_widget.count()):
            item = self.file_list_widget.item(row)
            if self._normalize_path(item.data(Qt.ItemDataRole.UserRole)) == key:
                return item
        return None

    def _on_add_files_clicked(self) -> None:
        """Add one or more .img files to the workspace (deduped)."""
        start_dir = os.path.dirname(self.current_filepath) if self.current_filepath else self.app_config.last_import_dir
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Add .img files", start_dir, "IMG files (*.img);;All files (*)"
        )
        if not paths:
            return
        self.app_config.last_import_dir = os.path.dirname(paths[0])

        was_empty = self.file_list_widget.count() == 0
        existing = {self._normalize_path(p) for p in self._workspace_paths()}
        first_added: str | None = None
        for path in paths:
            key = self._normalize_path(path)
            if key in existing:
                continue
            existing.add(key)
            self._add_workspace_item(path)
            if first_added is None:
                first_added = path

        if was_empty and first_added is not None:
            self._activate_workspace_path(first_added)
        self._schedule_session_save()

    def _on_remove_files_clicked(self) -> None:
        """Remove the selected file(s) from the workspace (cuts are retained)."""
        items = self.file_list_widget.selectedItems()
        if not items:
            return

        removed_active = False
        # Remove in descending row order so earlier indices stay valid.
        for item in sorted(items, key=self.file_list_widget.row, reverse=True):
            path = item.data(Qt.ItemDataRole.UserRole)
            if self.current_filepath and self._normalize_path(path) == self._normalize_path(self.current_filepath):
                removed_active = True
            # Cuts stay in self._file_cuts keyed by path, so re-adding restores them.
            self.file_list_widget.takeItem(self.file_list_widget.row(item))

        if removed_active:
            self.current_filepath = None
            if self.file_list_widget.count() > 0:
                first_path = self.file_list_widget.item(0).data(Qt.ItemDataRole.UserRole)
                self._activate_workspace_path(first_path)
            else:
                self._clear_workspace_view()
        self._schedule_session_save()

    def _clear_workspace_view(self) -> None:
        """Reset the image + cuts to the empty state (no active file)."""
        self.cuts_dock.clear_cuts_list()
        self._clear_active_cut_selection()
        self.current_filepath = None
        self.status_label.setText("No file loaded. Add files, then double-click one to open it.")

    def _on_workspace_item_activated(self, item: QListWidgetItem) -> None:
        path = item.data(Qt.ItemDataRole.UserRole)
        if path:
            self._activate_workspace_path(path)

    def _activate_workspace_path(self, path: str) -> None:
        """Make ``path`` the active image, swapping its cuts in/out."""
        # Cancel an in-progress cut/area/autocut so half-placed markers are discarded.
        if self.cut_mode_active or self.area_mode_active or self.autocut_mode_active:
            self._cancel_active_placement()

        # Capture the outgoing file's cuts + areas before the lists are repopulated.
        self._store_current_file_cuts()
        self._store_current_file_areas()

        if not os.path.exists(path):
            item = self._find_workspace_item(path)
            if item is not None:
                item.setForeground(QBrush(QColor(150, 150, 150)))
                item.setToolTip(f"{path}\n(missing)")
            self.status_label.setText(f"File not found: {path}")
            return

        if not self._load_path(path):
            return

        self._restore_file_cuts(path)
        self._restore_file_areas(path)
        self._maybe_auto_apply_template(path)

        # Sync the list highlight to the active file without re-triggering handlers.
        item = self._find_workspace_item(path)
        if item is not None:
            block = self.file_list_widget.blockSignals(True)
            self.file_list_widget.setCurrentItem(item)
            self.file_list_widget.blockSignals(block)

        self._schedule_session_save()

    # ------------------------------------------------------------------
    # Stable numbering + display labels for cuts/areas
    # ------------------------------------------------------------------
    @staticmethod
    def _next_number(list_widget) -> int:
        """Next stable identifier (max existing ``num`` + 1) for a cut/area list.

        The identifier is stored in each item's dict and never changes once
        assigned, so a rename or reorder preserves it. Deleted numbers are not
        reused per se, but a gap left by a deletion can be filled by a later
        addition once it is no longer the maximum.
        """
        best = 0
        for row in range(list_widget.count()):
            item = list_widget.item(row)
            if item is None:
                continue
            data = item.data(Qt.ItemDataRole.UserRole)
            if isinstance(data, dict) and isinstance(data.get('num'), int):
                best = max(best, data['num'])
        return best + 1

    @staticmethod
    def _ensure_numbers(dicts: list[dict]) -> None:
        """In-place: migrate legacy dicts, giving each a stable ``num``/``name``.

        Dicts loaded from older sessions (or templates) have no ``num``; assign
        them numbers above the current maximum so existing identifiers are kept.
        """
        nums = [d['num'] for d in dicts if isinstance(d.get('num'), int)]
        nxt = (max(nums) + 1) if nums else 1
        for d in dicts:
            if not isinstance(d.get('num'), int):
                d['num'] = nxt
                nxt += 1
            d.setdefault('name', '')

    @staticmethod
    def _label_for(kind: str, data: dict) -> str:
        """Display label ``"<num>: <name>"`` when named, else ``"<Kind> <num>"``."""
        num = data.get('num')
        name = str(data.get('name') or '').strip()
        if name:
            return f"{num}: {name}" if num is not None else name
        return f"{kind} {num}" if num is not None else kind

    def _cut_label(self, data: dict) -> str:
        return self._label_for("Cut", data)

    def _area_label(self, data: dict) -> str:
        return self._label_for("Area", data)

    def _cut_direction(self, data: dict, coords) -> tuple[str, int | None]:
        """Describe a cut's orientation for the report as ``(label, angle_deg)``.

        Fixed modes report their letter (``H``/``V`` screen, ``L``/``T`` radial)
        or, for a U/V crystal lock, the Miller axis letter (``H``/``K``/``L``).
        An unlocked cut reports its raw screen angle from +X folded to 0-180 deg.
        ``angle_deg`` is the integer degrees for the CSV (``None`` for a fixed
        mode, which has no numeric angle to report).
        """
        if data.get('fix_horizontal'):
            return "H", None
        if data.get('fix_vertical'):
            return "V", None
        if data.get('fix_longitudinal'):
            return "L", None
        if data.get('fix_transverse'):
            return "T", None
        if data.get('fix_u') or data.get('fix_v'):
            geom = self.vm.get_slice_geometry()
            axes = geom.inplane_axis_dirs() if geom is not None else None
            if axes is not None:
                _, _, u_index, v_index = axes
                return 'HKL'[u_index if data.get('fix_u') else v_index], None
            return ("U" if data.get('fix_u') else "V"), None
        # Unlocked: raw screen angle from +X, folded to 0-180 (a line is undirected).
        x1, y1, x2, y2 = coords
        deg = int(round(float(np.degrees(np.arctan2(y2 - y1, x2 - x1))))) % 180
        return f"{deg}°", deg

    # ------------------------------------------------------------------
    # Session persistence
    # ------------------------------------------------------------------
    def _collect_current_cuts(self) -> list[dict]:
        """Snapshot the active file's cuts from the cuts list (as copies)."""
        cuts: list[dict] = []
        widget = self.cuts_dock.cuts_list
        for row in range(widget.count()):
            item = widget.item(row)
            data = item.data(Qt.ItemDataRole.UserRole)
            if isinstance(data, dict):
                cuts.append(dict(data))
        return cuts

    def _store_current_file_cuts(self) -> None:
        """Persist the active file's live cuts into the in-memory map."""
        if self.current_filepath:
            self._file_cuts[self.current_filepath] = self._collect_current_cuts()

    def _restore_file_cuts(self, path: str) -> None:
        """Repopulate the cuts list from the stored cuts for ``path``."""
        self.cuts_dock.clear_cuts_list()
        self.active_cut_index = -1
        stored = [dict(c) for c in self._file_cuts.get(path, [])]
        self._ensure_numbers(stored)
        # add_cut_to_list selects each item as it is added; block the list's signals
        # so each add does not fire a full (and here pointless) selection cycle
        # (compute_cut + fit + overlay rebuild). We deselect everything right after.
        lst = self.cuts_dock.cuts_list
        blocked = lst.blockSignals(True)
        try:
            for cut_data in stored:
                self.cuts_dock.add_cut_to_list(self._cut_label(cut_data), cut_data)
        finally:
            lst.blockSignals(blocked)
        # Leave no cut active so the restored cuts render as static overlays until
        # the user picks one.
        self._clear_active_cut_selection()
        self._refresh_peak_report()

    def _schedule_session_save(self) -> None:
        """Restart the debounced autosave (no-op while restoring)."""
        if self._restoring_session:
            return
        self._session_save_timer.start()

    def _save_session_now(self) -> None:
        """Serialize the workspace + all files' cuts to disk."""
        if self._restoring_session:
            return
        # Make sure the live active cuts + areas are captured before serializing.
        self._store_current_file_cuts()
        self._store_current_file_areas()
        files = self._workspace_paths()
        keys = {self._normalize_path(p) for p in files}
        cuts = {
            path: clist
            for path, clist in self._file_cuts.items()
            if self._normalize_path(path) in keys
        }
        areas = {
            path: alist
            for path, alist in self._file_areas.items()
            if self._normalize_path(path) in keys
        }
        session = Session(
            files=files,
            active_file=self.current_filepath,
            cuts=cuts,
            areas=areas,
            templates=self._templates,
            active_template=self._active_template,
            auto_apply_template=self._auto_apply_template,
            app_config=self.app_config,
        )
        try:
            save_session(session)
        except Exception:
            # Autosave should never crash the UI.
            pass

    def _restore_session(self) -> None:
        """Rebuild the workspace, active file, and cuts from the saved session."""
        self._restoring_session = True
        try:
            session = load_session()
            for path in session.files:
                self._add_workspace_item(path)
            workspace_keys = {self._normalize_path(p) for p in session.files}
            self._file_cuts = {
                path: list(clist)
                for path, clist in session.cuts.items()
                if self._normalize_path(path) in workspace_keys
            }
            self._file_areas = {
                path: list(alist)
                for path, alist in session.areas.items()
                if self._normalize_path(path) in workspace_keys
            }

            # Restore templates + auto-apply state into the dock.
            self._templates = {name: list(cuts) for name, cuts in session.templates.items()}
            self._active_template = session.active_template if session.active_template in self._templates else None
            self._auto_apply_template = bool(session.auto_apply_template)
            self.cuts_dock.set_templates(sorted(self._templates), self._active_template)
            self.cuts_dock.set_auto_apply(self._auto_apply_template)

            # Restore user preferences (report columns + new-cut defaults) and apply them.
            self.app_config = session.app_config
            self._apply_app_config()

            active = None
            if session.active_file and os.path.exists(session.active_file) \
                    and self._normalize_path(session.active_file) in workspace_keys:
                active = session.active_file
            else:
                for path in session.files:
                    if os.path.exists(path):
                        active = path
                        break

            if active is not None:
                if self._load_path(active):
                    self._restore_file_cuts(active)
                    self._restore_file_areas(active)
                    item = self._find_workspace_item(active)
                    if item is not None:
                        block = self.file_list_widget.blockSignals(True)
                        self.file_list_widget.setCurrentItem(item)
                        self.file_list_widget.blockSignals(block)
        finally:
            self._restoring_session = False

    # ------------------------------------------------------------------
    # Cut templates
    # ------------------------------------------------------------------
    def _on_save_template_clicked(self) -> None:
        """Capture the current image's cuts as a named, reusable template."""
        cuts = self._collect_current_cuts()
        if not cuts:
            self.status_label.setText("Create at least one cut before saving a template.")
            return
        suggested = self._active_template or f"Template {len(self._templates) + 1}"
        name, ok = QInputDialog.getText(self, "Save cut template", "Template name:", text=suggested)
        name = name.strip()
        if not ok or not name:
            return
        geom = self.vm.get_slice_geometry()
        self._templates[name] = capture_template(cuts, geom)
        self._active_template = name
        self.cuts_dock.set_templates(sorted(self._templates), name)
        self._schedule_session_save()
        note = "" if geom is not None else " (no HKL calibration — will only match same-grid images)"
        self.status_label.setText(f"Saved template '{name}' with {len(cuts)} cut(s).{note}")

    def _on_apply_template_clicked(self, name: str) -> None:
        template = self._templates.get(name)
        if template is None:
            return
        self._active_template = name
        self._apply_template_to_current(template)

    def _on_delete_template_clicked(self, name: str) -> None:
        if name not in self._templates:
            return
        del self._templates[name]
        if self._active_template == name:
            self._active_template = next(iter(sorted(self._templates)), None)
        self.cuts_dock.set_templates(sorted(self._templates), self._active_template)
        self._schedule_session_save()
        self.status_label.setText(f"Deleted template '{name}'.")

    def _on_template_selected(self, name: str) -> None:
        self._active_template = name or None
        self._schedule_session_save()

    def _on_auto_apply_toggled(self, enabled: bool) -> None:
        self._auto_apply_template = bool(enabled)
        self._schedule_session_save()

    def _apply_template_to_current(self, template_cuts: list[dict]) -> None:
        """Replace the current image's cuts with the template's, re-projected via HKL."""
        if not self.vm.model.is_open():
            self.status_label.setText("Load an image before applying a cut template.")
            return
        geom = self.vm.get_slice_geometry()
        cut_data_list, max_oop, n_fallback = apply_template(template_cuts, geom)

        self.cuts_dock.clear_cuts_list()
        self.active_cut_index = -1
        for idx, cut_data in enumerate(cut_data_list):
            if not cut_data.get("color"):
                cut_data["color"] = self._cut_color_for_index(idx).name()
            cut_data['num'] = self._next_number(self.cuts_dock.cuts_list)
            cut_data.setdefault('name', '')
            self.cuts_dock.add_cut_to_list(self._cut_label(cut_data), cut_data)
        # Leave no cut active; render the applied cuts as overlays.
        self._clear_active_cut_selection()
        self._store_current_file_cuts()
        self._schedule_session_save()

        msg = f"Applied template: {len(cut_data_list)} cut(s)."
        notes = []
        if n_fallback:
            notes.append(f"{n_fallback} placed by pixel copy (no HKL match)")
        if max_oop > 1e-3:
            notes.append(f"up to {max_oop:.3g} 1/Å off-plane; snapped into the slice")
        if notes:
            msg += " " + "; ".join(notes) + "."
        self.status_label.setText(msg)

    def _maybe_auto_apply_template(self, path: str) -> None:
        """Auto-apply the selected template to a freshly loaded file that has no cuts."""
        if not self._auto_apply_template or not self._active_template:
            return
        template = self._templates.get(self._active_template)
        if not template:
            return
        if self._file_cuts.get(path) or self.cuts_dock.cuts_list.count() > 0:
            return  # never clobber existing cuts / avoid duplicates on re-open
        self._apply_template_to_current(template)

    def _update_slice_info_bar(self) -> None:
        """Refresh the reciprocal-space info bar above the image."""
        if not hasattr(self, "slice_info_label"):
            return
        try:
            self.slice_info_label.setText(self.vm.format_slice_info())
        except Exception as exc:  # pragma: no cover - display only
            self.slice_info_label.setText(f"Slice info unavailable: {exc}")
    
    def _update_canvas(self, data: np.ndarray) -> None:
        """Render the image data as a heatmap using PyQtGraph."""
        if data.size == 0:
            if hasattr(self, 'image_view'):
                self.image_view.clear()
            self.vm.image_size = (0, 0)
            return
        
        # Get the intensity scaling values
        low_value = self.vm.low_value
        high_value = self.vm.high_value
        self._update_intensity_labels(low_value, high_value)
        self._update_slider_values(low_value, high_value)
        
        height, width = data.shape
        self.vm.image_size = (width, height)
        
        # Apply intensity scaling to the data for display
        display_data = np.clip(data, low_value, high_value)
        
        # Apply log scaling if enabled
        if self.vm.intensity_mode == "log":
            # Normalize to 0-1 range
            normalized = (display_data - low_value) / (high_value - low_value + 1e-10)
            # Apply log scaling
            display_data = low_value + (high_value - low_value) * np.log10(1.0 + 9.0 * normalized) / np.log10(10.0)
        
        # Set the image data in PyQtGraph ImageView
        # Transpose because PyQtGraph expects (width, height) but numpy is (height, width)
        self.image_view.setImage(display_data.T, autoRange=True, autoLevels=False, 
                                 levels=(low_value, high_value))
        
        # Apply zoom
        self._update_zoom_display()
    
    def _configure_intensity_controls(self, data: np.ndarray) -> None:
        # Delegated to ViewModel; keep this method for backward compatibility
        self.vm.configure_intensity_controls(data)
    
    def _update_slider_values(self, low: float, high: float) -> None:
        """Update slider positions based on data values."""
        if self.vm.data_min is None or self.vm.data_max is None:
            return
        # Map data values to slider range (0-1000)
        data_range = self.vm.data_max - self.vm.data_min
        if data_range > 0:
            low_pos = int((low - self.vm.data_min) / data_range * 1000)
            high_pos = int((high - self.vm.data_min) / data_range * 1000)
        else:
            low_pos = 0
            high_pos = 1000
        
        self._slider_update_in_progress = True
        self.low_slider.setValue(low_pos)
        self.high_slider.setValue(high_pos)
        self.low_entry.setText(f"{low:.3g}")
        self.high_entry.setText(f"{high:.3g}")
        self._slider_update_in_progress = False
    
    def on_canvas_motion(self, pos) -> None:
        """Handle mouse movement over the canvas to show pixel info."""
        try:
            data = self.vm.get_data()
        except Exception:
            self.cursor_label.setText("Load an image to inspect pixels.")
            self._handle_cut_mode_mouse_motion(None, pos, False)
            return

        width, height = self.vm.image_size
        if width == 0 or height == 0:
            self._handle_cut_mode_mouse_motion(None, pos, False)
            return
        
        # Get mouse position in scene coordinates
        if hasattr(self, 'image_view'):
            mouse_point = self.image_view.getView().mapSceneToView(pos)
            # PyQtGraph coordinates after transpose: x is column, y is row
            # We displayed data.T, so view coordinates map directly to data indices
            x_float = float(mouse_point.x())
            y_float = float(mouse_point.y())
            x = int(x_float)
            y = int(y_float)
        else:
            self._handle_cut_mode_mouse_motion(None, pos, False)
            return
        inside_bounds = 0 <= x < width and 0 <= y < height

        if not inside_bounds:
            self.cursor_label.setText("Outside image bounds.")
            self._handle_cut_mode_mouse_motion(mouse_point, pos, False)
            return

        try:
            pixel_value, coords = self.vm.get_pixel_info(x, y)
        except Exception as exc:
            self.cursor_label.setText(f"Error reading pixel: {exc}")
            self._handle_cut_mode_mouse_motion(mouse_point, pos, True)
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
        self._handle_cut_mode_mouse_motion(mouse_point, pos, True)
    
    def _refresh_canvas(self) -> None:
        # refresh using ViewModel; if no reader opened, nothing to do
        try:
            data = self.vm.get_data()
        except Exception:
            return
        self._update_canvas(data)
    
    def on_low_slider_change(self, value: int) -> None:
        if self._slider_update_in_progress or self.vm.data_min is None or self.vm.data_max is None:
            return
        
        self._slider_update_in_progress = True
        
        # Convert slider value (0-1000) to data value
        data_range = self.vm.data_max - self.vm.data_min
        val = self.vm.data_min + (value / 1000.0) * data_range

        high = self.vm.high_value
        if val >= high:
            val = high - 1e-6
        val = max(self.vm.data_min, min(val, self.vm.data_max))

        self.vm.low_value = val
        self.low_entry.setText(f"{val:.3g}")
        self._slider_update_in_progress = False
        self._refresh_canvas()
    
    def on_high_slider_change(self, value: int) -> None:
        if self._slider_update_in_progress or self.vm.data_min is None or self.vm.data_max is None:
            return
        
        self._slider_update_in_progress = True
        
        # Convert slider value (0-1000) to data value
        data_range = self.vm.data_max - self.vm.data_min
        val = self.vm.data_min + (value / 1000.0) * data_range

        low = self.vm.low_value
        if val <= low:
            val = low + 1e-6
        val = max(self.vm.data_min, min(val, self.vm.data_max))

        self.vm.high_value = val
        self.high_entry.setText(f"{val:.3g}")
        self._slider_update_in_progress = False
        self._refresh_canvas()
    
    def on_intensity_mode_change(self) -> None:
        if self.linear_radio.isChecked():
            self.vm.set_intensity_mode("linear")
        else:
            self.vm.set_intensity_mode("log")
        self._refresh_canvas()
    
    def on_low_entry_commit(self) -> None:
        try:
            value = float(self.low_entry.text().strip())
        except ValueError:
            self.low_entry.setText(f"{self.vm.low_value:.3g}")
            return
        
        if self.vm.data_min is not None and self.vm.data_max is not None:
            value = max(self.vm.data_min, min(value, self.vm.data_max))
            if value >= self.vm.high_value:
                value = self.vm.high_value - 1e-6
            self.vm.low_value = value
            self._update_slider_values(self.vm.low_value, self.vm.high_value)
            self._refresh_canvas()
    
    def on_high_entry_commit(self) -> None:
        try:
            value = float(self.high_entry.text().strip())
        except ValueError:
            self.high_entry.setText(f"{self.vm.high_value:.3g}")
            return
        
        if self.vm.data_min is not None and self.vm.data_max is not None:
            value = max(self.vm.data_min, min(value, self.vm.data_max))
            if value <= self.vm.low_value:
                value = self.vm.low_value + 1e-6
            self.vm.high_value = value
            self._update_slider_values(self.vm.low_value, self.vm.high_value)
            self._refresh_canvas()
    
    def _update_intensity_labels(self, low_value: float, high_value: float) -> None:
        self.low_label.setText(f"{low_value:.3g}")
        self.high_label.setText(f"{high_value:.3g}")
    
    # --- Cut handling methods ---

    def _ensure_crosshair_items(self) -> None:
        """Create the crosshair graphics items if they do not exist."""
        if not hasattr(self, 'image_view'):
            return

        scene = self.image_view.scene
        size = 14
        line_len = 18

        if self._crosshair_box_item is None:
            self._crosshair_box_item = QGraphicsRectItem(-size / 2, -size / 2, size, size)
            self._crosshair_box_item.setPen(self._crosshair_pen)
            self._crosshair_box_item.setBrush(QBrush(Qt.GlobalColor.transparent))
            self._crosshair_box_item.setZValue(200)
            self._crosshair_box_item.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
            scene.addItem(self._crosshair_box_item)

        if self._crosshair_h_line is None:
            self._crosshair_h_line = QGraphicsLineItem(-line_len / 2, 0, line_len / 2, 0)
            self._crosshair_h_line.setPen(self._crosshair_pen)
            self._crosshair_h_line.setZValue(200)
            self._crosshair_h_line.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
            scene.addItem(self._crosshair_h_line)

        if self._crosshair_v_line is None:
            self._crosshair_v_line = QGraphicsLineItem(0, -line_len / 2, 0, line_len / 2)
            self._crosshair_v_line.setPen(self._crosshair_pen)
            self._crosshair_v_line.setZValue(200)
            self._crosshair_v_line.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
            scene.addItem(self._crosshair_v_line)

        for item in (self._crosshair_box_item, self._crosshair_h_line, self._crosshair_v_line):
            if item is not None:
                item.setVisible(False)

    def _set_crosshair_visible(self, visible: bool, scene_pos: QPointF | None = None) -> None:
        """Show or hide the crosshair overlay at the given scene position."""
        if not hasattr(self, 'image_view'):
            return
        self._ensure_crosshair_items()
        for item in (self._crosshair_box_item, self._crosshair_h_line, self._crosshair_v_line):
            if item is None:
                continue
            if scene_pos is not None:
                item.setPos(scene_pos)
            item.setVisible(visible)

    def _remove_preview_line(self) -> None:
        """Remove the temporary preview line, if any."""
        if self.preview_line is not None:
            self._remove_plot_item(self.preview_line)
            self.preview_line = None
    
    def _plot_view(self):
        if not hasattr(self, 'image_view'):
            raise RuntimeError("Image view has not been initialized")
        return self.image_view.getView()
    
    def _add_plot_item(self, item: QGraphicsItem | pg.GraphicsObject | None) -> None:
        if item is None or not hasattr(self, 'image_view'):
            return
        self._plot_view().addItem(item)
    
    def _remove_plot_item(self, item: QGraphicsItem | pg.GraphicsObject | None) -> None:
        if item is None or not hasattr(self, 'image_view'):
            return
        self._plot_view().removeItem(item)

    def _add_marker_graphic(self, marker: DraggableMarker) -> None:
        if not hasattr(self, 'image_view'):
            return
        view = self.image_view.getView()
        marker.set_view(view)
        scene = view.scene()
        if scene is not None:
            scene.addItem(marker)

    @staticmethod
    def _remove_marker_graphic(marker: DraggableMarker) -> None:
        scene = marker.scene()
        if scene is not None:
            scene.removeItem(marker)

    def _cut_color_for_index(self, index: int) -> QColor:
        base_color = pg.intColor(index, hues=12, values=1, alpha=255)
        return QColor(base_color.red(), base_color.green(), base_color.blue())

    def _cut_color_from_data(self, cut_data: dict[str, Any] | None, index: int) -> QColor:
        if cut_data is not None:
            stored_color = cut_data.get('color')
            if isinstance(stored_color, str):
                color = QColor(stored_color)
                if color.isValid():
                    return color
            color = self._cut_color_for_index(index)
            cut_data['color'] = color.name()
            return color
        return self._cut_color_for_index(index)

    def _color_for_cut_index(self, index: int) -> QColor:
        if index < 0 or index >= self.cuts_dock.cuts_list.count():
            return self._cut_color_for_index(max(index, 0))
        color = self.cuts_dock.get_cut_color(index)
        if color is not None:
            return color
        item = self.cuts_dock.cuts_list.item(index)
        cut_data = item.data(Qt.ItemDataRole.UserRole) if item is not None else None
        return self._cut_color_from_data(cut_data, index)

    def _style_active_cut_line(self) -> None:
        if self.cut_line is None or self.active_cut_index < 0:
            return
        color = self._color_for_cut_index(self.active_cut_index)
        pen = pg.mkPen(color, width=3.5, style=Qt.PenStyle.DashLine)
        self.cut_line.setPen(pen)
        self.cut_line.setZValue(95)

    def _apply_active_marker_styles(self) -> None:
        if len(self.cut_markers) != 2 or self.active_cut_index < 0:
            return
        color = self._color_for_cut_index(self.active_cut_index)
        self.cut_markers[0].set_marker_color(color, fill_opacity=180, hollow=False)
        self.cut_markers[1].set_marker_color(color, fill_opacity=40, hollow=True)

    def _create_overlay_marker(
        self,
        x: float,
        y: float,
        color: QColor,
        *,
        filled: bool,
        size: float = 8.0,
        z_offset: float = 0.0,
        symbol: str = 'o',
    ) -> pg.ScatterPlotItem:
        pen_width = 1.8 if filled else 1.4
        pen = pg.mkPen(color, width=pen_width)
        if filled:
            brush_color = QColor(color)
            brush_color.setAlpha(170)
        else:
            brush_color = QColor(255, 255, 255, 0)
        marker = pg.ScatterPlotItem(
            [x],
            [y],
            symbol=symbol,
            size=size,
            pen=pen,
            brush=pg.mkBrush(brush_color),
        )
        marker.setOpacity(0.9 if filled else 0.85)
        marker.setZValue(6 + z_offset)
        marker.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        self._add_plot_item(marker)
        return marker

    def _update_active_center_marker(self) -> None:
        """Draw/move an 'X' at the active cut's midpoint; hide it when no cut is active."""
        if not hasattr(self, "image_view"):
            return
        coords = self.current_cut_coords
        if coords is None or self.active_cut_index < 0:
            self._remove_active_center_marker()
            return
        x1, y1, x2, y2 = coords
        mx = (float(x1) + float(x2)) / 2.0
        my = (float(y1) + float(y2)) / 2.0
        color = self._color_for_cut_index(self.active_cut_index)
        if self.cut_center_marker is None:
            self.cut_center_marker = self._create_overlay_marker(
                mx, my, color, filled=False, size=12.0, symbol='x', z_offset=94.0
            )
            self.cut_center_marker.setOpacity(1.0)
        else:
            self.cut_center_marker.setData([mx], [my])
            self.cut_center_marker.setPen(pg.mkPen(color, width=1.8))

    def _remove_active_center_marker(self) -> None:
        if self.cut_center_marker is not None:
            self._remove_plot_item(self.cut_center_marker)
            self.cut_center_marker = None

    def _refresh_marker_positions(self) -> None:
        # Re-anchoring markers to their (unchanged) data coords on a view range change
        # must not trigger a cut recompute; setPos fires the marker's move callback.
        prev = self._suppress_marker_callback
        self._suppress_marker_callback = True
        try:
            for marker in self.cut_markers:
                marker.refresh_scene_position()
        finally:
            self._suppress_marker_callback = prev

    def _on_view_range_changed(self, *_: Any) -> None:
        # Bins re-cull to the new FOV / zoom (debounced) even when no markers exist,
        # e.g. a restored active cut.
        self._schedule_bins_redraw()
        if not self.cut_markers:
            return
        self._refresh_marker_positions()

    def _set_cut_line_enabled(self, enabled: bool) -> None:
        if self.cut_line is not None:
            self.cut_line.set_enabled(enabled)

    def _on_active_cut_line_clicked(self) -> None:
        """A plain click on the active cut line deselects it (toggle off)."""
        # Defer: _clear_active_cut_selection() deletes the cut_line item that is
        # currently handling this click; tearing it down synchronously inside its
        # own event handler can crash. Run on the next event-loop tick instead.
        QTimer.singleShot(0, self._clear_active_cut_selection)

    def _update_view_mouse_mode(self) -> None:
        if not hasattr(self, "image_view"):
            return
        view = self.image_view.getView()
        # Keep pan/zoom always available. Marker/line drags are consumed by the
        # graphics items themselves, so the ViewBox never pans mid-edit; disabling
        # it here would only kill the pan/zoom the user expects.
        view.setMouseEnabled(x=True, y=True)
        self._set_cut_line_enabled(self.active_cut_index >= 0)

    def _update_preview_line(self, mouse_point: QPointF | None) -> None:
        """Update or hide the preview line while placing the second marker."""
        if mouse_point is None or len(self.cut_markers) != 1:
            self._remove_preview_line()
            return

        x1, y1 = self.cut_markers[0].get_data_pos()
        x2 = float(mouse_point.x())
        y2 = float(mouse_point.y())

        if self.preview_line is None:
            pen = pg.mkPen(QColor(0, 210, 255), width=2, style=Qt.PenStyle.DotLine)
            self.preview_line = pg.PlotDataItem(pen=pen)
            self._add_plot_item(self.preview_line)

        self.preview_line.setData([x1, x2], [y1, y2])

    def _handle_cut_mode_mouse_motion(self, mouse_point: QPointF | None, scene_pos: QPointF, inside_bounds: bool) -> None:
        """Update overlays based on mouse motion when creating a cut."""
        if not self.cut_mode_active:
            self._set_crosshair_visible(False)
            self._remove_preview_line()
            return

        if inside_bounds and mouse_point is not None:
            self._set_crosshair_visible(True, scene_pos)
            self._update_preview_line(mouse_point)
        else:
            self._set_crosshair_visible(False)
            self._remove_preview_line()

    def _create_marker(self, x: float, y: float, role: str) -> DraggableMarker:
        """Create a draggable marker with styling for its role."""
        color = (90, 220, 130) if role == "start" else (230, 90, 150)
        marker = DraggableMarker(x, y, size=15, color=color)
        marker.on_position_changed = self._on_marker_moved
        marker.on_drag_start = self._on_marker_drag_start
        marker.role = role
        self._add_marker_graphic(marker)
        self.cut_markers.append(marker)
        return marker

    def _update_active_cut_data(self, x1: float, y1: float, x2: float, y2: float) -> None:
        """Persist updated coordinates back to the selected cut item."""
        current_item = self.cuts_dock.cuts_list.currentItem()
        if current_item is None:
            return
        cut_data = current_item.data(Qt.ItemDataRole.UserRole) or {}
        cut_data.update({'x1': x1, 'y1': y1, 'x2': x2, 'y2': y2})
        current_item.setData(Qt.ItemDataRole.UserRole, cut_data)
        self._schedule_session_save()

    def _update_active_cut_params(self, **fields) -> None:
        """Write parameter edits (bin/step/units/constraints) back to the active cut."""
        current_item = self.cuts_dock.cuts_list.currentItem()
        if current_item is None:
            return
        cut_data = current_item.data(Qt.ItemDataRole.UserRole) or {}
        cut_data.update(fields)
        current_item.setData(Qt.ItemDataRole.UserRole, cut_data)
        self._schedule_session_save()

    def _placing_new_element(self) -> bool:
        """True while a new cut/area is being placed (any placement mode active)."""
        return bool(self.cut_mode_active or self.area_mode_active or self.autocut_mode_active)

    def _inactive_overlay_opacity(self) -> float:
        """Dim inactive overlays while placing a new element; normal otherwise."""
        return self.DIMMED_OVERLAY_OPACITY if self._placing_new_element() else self.NORMAL_OVERLAY_OPACITY

    def _refresh_all_overlays(self) -> None:
        """Rebuild both cut and area overlays so the current fade level is applied."""
        self._rebuild_cut_overlays()
        self._rebuild_area_overlays()

    def _deselect_active_for_placement(self) -> None:
        """Drop the active cut/area to faded overlays before a new element is placed.

        Entering placement mode removes the active cut's draggable line/markers (and
        the area ROI); without this the just-finished element would vanish entirely
        (no active graphic, no rebuilt overlay) until the new one is completed, while
        older elements stayed faded — the inconsistent fade users saw. Rebuilding with
        no active index renders every existing cut/area as a uniform faded overlay.
        Constraint/template state is left intact so the new cut inherits it.
        """
        if self.active_cut_index >= 0 or self.current_cut_coords is not None:
            self.active_cut_index = -1
            self.current_cut_coords = None
            lst = self.cuts_dock.cuts_list
            prev = lst.blockSignals(True)
            lst.clearSelection()
            lst.setCurrentRow(-1)
            lst.blockSignals(prev)
        if self.active_area_index >= 0:
            self._clear_active_area_roi()
            self.active_area_index = -1
            alst = self.areas_dock.areas_list
            prev = alst.blockSignals(True)
            alst.clearSelection()
            alst.setCurrentRow(-1)
            alst.blockSignals(prev)
        # Always rebuild both so the dim-while-placing level applies even when no
        # element was active (existing cuts/areas still need to fade for placement).
        self._refresh_all_overlays()

    def _on_make_cut_clicked(self) -> None:
        """Handle the 'Make Cut' button click."""
        if not self.vm.model.is_open():
            QMessageBox.warning(self, "No Image", "Please load an image first.")
            return
        
        # Toggle cut mode
        self.cut_mode_active = not self.cut_mode_active

        if self.cut_mode_active:
            # Placing a cut, autocut-on-click, and area-on-click are mutually exclusive.
            if self.autocut_mode_active:
                self.autocut_mode_active = False
                self.cuts_dock.set_autocut_mode(False)
            if self.area_mode_active:
                self.area_mode_active = False
                self.areas_dock.set_area_mode(False)
            # Clear previous markers
            self._clear_cut_markers()
            self._remove_preview_line()
            # Deselect the active cut/area so it shows as a faded overlay (not vanished)
            # while the new cut is being placed.
            self._deselect_active_for_placement()
            self.cuts_dock.make_cut_btn.setText("Cancel Cut")
            self.status_label.setText("Cut mode: click to place START point (green), then END point (magenta). Right-click to cancel.")
            self._set_viewbox_menu_enabled(False)

            # Connect click handler for placing markers
            if not hasattr(self.image_view.scene, '_cut_click_connected'):
                self.image_view.scene.sigMouseClicked.connect(self._on_plot_clicked_for_cut)
                self.image_view.scene._cut_click_connected = True
        else:
            self._clear_cut_markers()
            self.cuts_dock.make_cut_btn.setText("Make Cut")
            self.status_label.setText(f"Loaded file: {os.path.basename(self.current_filepath or '')}")
            self._remove_preview_line()
            self._set_crosshair_visible(False)
            self._set_viewbox_menu_enabled(True)
            self._refresh_all_overlays()

    def _set_viewbox_menu_enabled(self, enabled: bool) -> None:
        """Toggle pyqtgraph's right-click context menu so right-click can cancel placement."""
        if not hasattr(self, "image_view"):
            return
        try:
            self.image_view.getView().setMenuEnabled(bool(enabled))
        except Exception:
            pass

    def _cancel_active_placement(self) -> None:
        """Abort any in-progress cut/area/autocut placement and restore normal state."""
        self.cut_mode_active = False
        self.autocut_mode_active = False
        self.area_mode_active = False
        self.cuts_dock.make_cut_btn.setText("Make Cut")
        self.cuts_dock.set_autocut_mode(False)
        self.areas_dock.set_area_mode(False)
        self._clear_cut_markers()
        self._remove_preview_line()
        self._set_crosshair_visible(False)
        self._set_viewbox_menu_enabled(True)
        self._refresh_all_overlays()
        self.status_label.setText(f"Loaded file: {os.path.basename(self.current_filepath or '')}")

    def _on_plot_clicked_for_cut(self, event) -> None:
        """Handle plot clicks when in cut mode, autocut mode, or area mode."""
        if not (self.cut_mode_active or self.autocut_mode_active or self.area_mode_active):
            return

        # Right-click aborts an in-progress placement (even after the first point).
        if event.button() == Qt.MouseButton.RightButton:
            self._cancel_active_placement()
            event.accept()
            return

        # Get click position in data coordinates
        pos = event.scenePos()
        mouse_point = self.image_view.getView().mapSceneToView(pos)
        x = float(mouse_point.x())
        y = float(mouse_point.y())

        # Check if click is within image bounds
        width, height = self.vm.image_size
        if not (0 <= x < width and 0 <= y < height):
            return

        if self.area_mode_active:
            self._on_integrate_area_click(x, y)
            return

        if self.autocut_mode_active:
            self._on_autocut_click(x, y)
            return

        # Add draggable marker at click position
        role = "start" if len(self.cut_markers) == 0 else "end"
        self._create_marker(x, y, role)

        if len(self.cut_markers) == 1:
            self.status_label.setText("Start point set. Move the cursor to preview the line, then click to set the end point.")

        # If we have two markers, create the cut
        if len(self.cut_markers) == 2:
            self._create_cut_from_markers()

    def _on_autocut_mode_toggled(self, checked: bool) -> None:
        """Toggle autocut click-mode: click a peak to drop perpendicular X/Y cuts."""
        if checked and not self.vm.model.is_open():
            QMessageBox.warning(self, "No Image", "Please load an image first.")
            self.cuts_dock.set_autocut_mode(False)
            return
        self.autocut_mode_active = checked
        if checked:
            # Cancel plain cut placement / area mode if active (mutually exclusive).
            if self.area_mode_active:
                self.area_mode_active = False
                self.areas_dock.set_area_mode(False)
            if self.cut_mode_active:
                self.cut_mode_active = False
                self.cuts_dock.make_cut_btn.setText("Make Cut")
                self._clear_cut_markers()
            self._remove_preview_line()
            self._set_crosshair_visible(False)
            self._deselect_active_for_placement()
            if not hasattr(self.image_view.scene, '_cut_click_connected'):
                self.image_view.scene.sigMouseClicked.connect(self._on_plot_clicked_for_cut)
                self.image_view.scene._cut_click_connected = True
            self._set_viewbox_menu_enabled(False)
            self.status_label.setText("Autocut: click near a peak to drop X + Y cuts through it. Right-click to cancel.")
        else:
            self._set_viewbox_menu_enabled(True)
            self._refresh_all_overlays()
            self.status_label.setText(f"Loaded file: {os.path.basename(self.current_filepath or '')}")

    def _on_autocut_click(self, cx: float, cy: float) -> None:
        """Drop two perpendicular (image X and Y) cuts through a click and auto-center each."""
        width, height = self.vm.image_size
        half = self.AUTOCUT_PROBE_HALF_LEN
        template = self._current_cut_template()

        def _clamp(x, y):
            return (min(max(x, 0.0), width - 1.0), min(max(y, 0.0), height - 1.0))

        # Snap a near-click onto the brightest nearby pixel, then walk the crossing
        # point onto the true 2-D peak center. Fall back to the snapped click if the
        # coupled walk can't lock a peak; each probe below is then auto-centered as
        # before along its own axis.
        cx, cy = snap_to_local_max(self.vm.get_data(), cx, cy, self.AUTOCUT_SNAP_RADIUS)
        px1, py1 = _clamp(cx - half, cy)
        px2, py2 = _clamp(cx + half, cy)
        bin_px, step_px = self._entered_bin_step_pixels(px1, py1, px2, py2)
        line_len = float(np.hypot(px2 - px1, py2 - py1))
        fit_step = min(max(line_len / 128.0, 0.5), max(step_px, 0.5))
        walk = find_peak_2d(
            cx, cy, self._sample_profile,
            half_len=half, bin_px=bin_px, fit_step=fit_step,
            bounds=(width, height), min_points=self.AUTO_CENTER_MIN_POINTS,
        )
        if walk is not None:
            cx, cy = walk.x, walk.y

        added: list[int] = []
        for dx, dy in ((1.0, 0.0), (0.0, 1.0)):  # image X (horizontal), then image Y (vertical)
            # Each cut gets only its own axis lock; never inherit the other direction's fix.
            cut_tmpl = dict(template)
            cut_tmpl['fix_horizontal'] = (dx == 1.0)
            cut_tmpl['fix_vertical'] = (dy == 1.0)
            cut_tmpl['fix_longitudinal'] = False
            cut_tmpl['fix_transverse'] = False
            cut_tmpl['fix_u'] = False
            cut_tmpl['fix_v'] = False
            x1, y1 = _clamp(cx - half * dx, cy - half * dy)
            x2, y2 = _clamp(cx + half * dx, cy + half * dy)
            bin_px, step_px = self._entered_bin_step_pixels(x1, y1, x2, y2)
            res = self._autocenter_endpoints(x1, y1, x2, y2, bin_px, step_px)
            if res is not None:
                coords, fit = res
                added.append(self._add_fitted_cut(coords, cut_tmpl, fit))

        if not added:
            self.status_label.setText("Autocut: no peak near the click; nothing added.")
            return
        # Selecting the row redraws its profile + fit overlay via _on_cut_selected.
        self.cuts_dock.cuts_list.setCurrentRow(added[-1])
        self._rebuild_cut_overlays()
        self._refresh_peak_report()
        self._schedule_session_save()
        self.status_label.setText(f"Autocut: added {len(added)} cut(s) through the peak.")

    # ------------------------------------------------------------------
    # Integrated area (2-D circle)
    # ------------------------------------------------------------------
    def _on_area_mode_toggled(self, checked: bool) -> None:
        """Toggle area click-mode: click a peak to grow an integration circle."""
        if checked and not self.vm.model.is_open():
            QMessageBox.warning(self, "No Image", "Please load an image first.")
            self.areas_dock.set_area_mode(False)
            return
        self.area_mode_active = checked
        if checked:
            # Mutually exclusive with plain cut placement and autocut.
            if self.cut_mode_active:
                self.cut_mode_active = False
                self.cuts_dock.make_cut_btn.setText("Make Cut")
                self._clear_cut_markers()
            if self.autocut_mode_active:
                self.autocut_mode_active = False
                self.cuts_dock.set_autocut_mode(False)
            self._remove_preview_line()
            self._set_crosshair_visible(False)
            self._deselect_active_for_placement()
            if not hasattr(self.image_view.scene, '_cut_click_connected'):
                self.image_view.scene.sigMouseClicked.connect(self._on_plot_clicked_for_cut)
                self.image_view.scene._cut_click_connected = True
            self._set_viewbox_menu_enabled(False)
            self.status_label.setText("Integrate Area: click near a peak to grow an integration circle. Right-click to cancel.")
        else:
            self._set_viewbox_menu_enabled(True)
            self._refresh_all_overlays()
            self.status_label.setText(f"Loaded file: {os.path.basename(self.current_filepath or '')}")

    def _area_r_max(self, cx: float, cy: float) -> int:
        """Growth cap (pixels): the configured cap, clamped to the nearest image edge."""
        width, height = self.vm.image_size
        edge = min(cx, cy, width - 1 - cx, height - 1 - cy)
        return int(max(8, min(self.AREA_MAX_RADIUS, edge)))

    def _walk_area_center(self, cx: float, cy: float) -> tuple[float, float]:
        """Snap a click near ``(cx, cy)`` to the brightest pixel, then walk onto the
        true 2-D peak center. Shared by the initial area click and Auto-center so both
        seed identically to autocut. Falls back to the snapped point if the walk fails.
        """
        data = self.vm.get_data()
        if data is None:
            return float(cx), float(cy)
        width, height = self.vm.image_size
        cx, cy = snap_to_local_max(data, cx, cy, self.AUTOCUT_SNAP_RADIUS)
        half = self.AUTOCUT_PROBE_HALF_LEN
        bin_px, step_px = self._entered_bin_step_pixels(cx - half, cy, cx + half, cy)
        fit_step = min(max((2.0 * half) / 128.0, 0.5), max(step_px, 0.5))
        walk = find_peak_2d(
            cx, cy, self._sample_profile,
            half_len=half, bin_px=bin_px, fit_step=fit_step,
            bounds=(width, height), min_points=self.AUTO_CENTER_MIN_POINTS,
        )
        if walk is not None:
            return float(walk.x), float(walk.y)
        return float(cx), float(cy)

    def _on_integrate_area_click(self, cx: float, cy: float) -> None:
        """Snap+walk onto the peak, grow the circle to background, and add an area."""
        data = self.vm.get_data()
        if data is None:
            return

        cx, cy = self._walk_area_center(cx, cy)
        result = expand_radius(data, cx, cy, r_max=self._area_r_max(cx, cy))
        index = self.areas_dock.areas_list.count()
        color = self._cut_color_for_index(index)
        area_data = {
            'kind': 'circle',
            'num': self._next_number(self.areas_dock.areas_list),
            'name': '',
            'cx': float(result.cx), 'cy': float(result.cy),
            'radius_px': float(result.radius),
            'color': color.name(),
        }
        self._fill_area_fit(area_data, result.raw, result.net, result.background, result.npix)
        name = self._area_label(area_data)
        # add_area_to_list selects the new row, which builds the editable ROI via
        # _on_area_selected; the fit dict is already attached above.
        self.areas_dock.add_area_to_list(name, area_data)
        self.areas_dock.set_area_color(index, color)
        self._refresh_peak_report()
        self._schedule_session_save()
        self._report_area_status(name, area_data)

    def _fill_area_fit(self, area_data: dict, raw: float, net: float,
                       background: float, npix: int) -> None:
        """Attach/refresh the results sub-dict on ``area_data`` (HKL + radius scaling)."""
        cx = float(area_data['cx'])
        cy = float(area_data['cy'])
        r = float(area_data['radius_px'])
        geom = self.vm.get_slice_geometry()
        center_hkl = None
        radius_recip = None
        if geom is not None:
            h, k, l = geom.pixel_to_hkl(cx, cy)
            center_hkl = [float(h), float(k), float(l)]
            try:
                _, _, inv_ang_per_px = geom.pixel_step_hkl()
                radius_recip = float(r * inv_ang_per_px)
            except Exception:
                radius_recip = None
        # Peak height above background at the center pixel (rough, for the report).
        height = None
        data = self.vm.get_data()
        if data is not None:
            xi, yi = int(round(cx)), int(round(cy))
            hh, ww = data.shape
            if 0 <= yi < hh and 0 <= xi < ww and np.isfinite(data[yi, xi]):
                height = float(data[yi, xi] - background)
        area_data['fit'] = {
            'center_px': [cx, cy],
            'center_hkl': center_hkl,
            'radius_px': r,
            'radius_recip': radius_recip,
            'net': float(net),
            'net_err': float(np.sqrt(max(float(raw), 0.0))),  # Poisson counting error
            'raw': float(raw),
            'background': float(background),
            'npix': int(npix),
            'height': height,
            'method': 'area',
        }

    def _recompute_area(self, area_data: dict) -> None:
        """Re-integrate at the area's current (dragged) center/radius, no re-expansion.

        Background is the mean of the annulus just outside the circle so a manually
        resized circle still reports a sensible background-subtracted net.
        """
        data = self.vm.get_data()
        if data is None:
            return
        cx = float(area_data['cx'])
        cy = float(area_data['cy'])
        r = float(area_data['radius_px'])
        raw, npix = disk_sum(data, cx, cy, r)
        outer_raw, outer_n = disk_sum(data, cx, cy, r + self.AREA_BG_RING)
        annulus_n = outer_n - npix
        background = (outer_raw - raw) / annulus_n if annulus_n > 0 else 0.0
        net = raw - background * npix
        self._fill_area_fit(area_data, raw, net, background, npix)

    def _report_area_status(self, name: str, area_data: dict) -> None:
        """Print the area's center + radius + net/raw/background to the status bar."""
        fit = area_data.get('fit', {})
        hkl = fit.get('center_hkl')
        if hkl is not None:
            where = f"HKL=({hkl[0]:.4f}, {hkl[1]:.4f}, {hkl[2]:.4f})"
        else:
            where = f"pixel=({area_data['cx']:.1f}, {area_data['cy']:.1f})"
        rr = fit.get('radius_recip')
        r_txt = f"{rr:.4g} 1/Å" if rr is not None else f"{fit.get('radius_px', 0.0):.1f} px"
        self.status_label.setText(
            f"{name}: {where}, radius={r_txt}, net={fit.get('net', 0.0):.4g}, "
            f"raw={fit.get('raw', 0.0):.4g}, bkg={fit.get('background', 0.0):.4g}"
        )

    # -- Area ROI + overlays -------------------------------------------
    def _clear_active_area_roi(self) -> None:
        if self.active_area_roi is not None:
            self._remove_plot_item(self.active_area_roi)
            self.active_area_roi = None

    def _build_active_area_roi(self, area_data: dict) -> None:
        """Draw the selected area as a draggable/resizable pyqtgraph CircleROI."""
        self._clear_active_area_roi()
        cx = float(area_data['cx'])
        cy = float(area_data['cy'])
        r = float(area_data['radius_px'])
        color = self._cut_color_from_data(area_data, max(self.active_area_index, 0))
        roi = pg.CircleROI(
            [cx - r, cy - r], [2.0 * r, 2.0 * r],
            pen=pg.mkPen(color, width=2), movable=True, rotatable=False,
        )
        roi.setZValue(80)
        self.active_area_roi = roi
        # Adding the ROI can emit a region-change; suppress the recompute for the
        # initial placement so it only fires on genuine user drags/resizes.
        self._suppress_area_roi_callback = True
        try:
            self._add_plot_item(roi)
        finally:
            self._suppress_area_roi_callback = False
        roi.sigRegionChangeFinished.connect(self._on_area_roi_changed)

    def _on_area_roi_changed(self) -> None:
        """Read the dragged ROI geometry, re-integrate, and refresh the report."""
        if self._suppress_area_roi_callback:
            return
        roi = self.active_area_roi
        if roi is None or self.active_area_index < 0:
            return
        if self.active_area_index >= self.areas_dock.areas_list.count():
            return
        pos = roi.pos()
        size = roi.size()
        r = float(size[0]) / 2.0
        cx = float(pos[0]) + r
        cy = float(pos[1]) + r
        item = self.areas_dock.areas_list.item(self.active_area_index)
        if item is None:
            return
        area_data = item.data(Qt.ItemDataRole.UserRole)
        if not isinstance(area_data, dict):
            return
        area_data['cx'] = cx
        area_data['cy'] = cy
        area_data['radius_px'] = max(r, 1.0)
        self._recompute_area(area_data)
        item.setData(Qt.ItemDataRole.UserRole, area_data)
        self._rebuild_area_overlays()
        self._refresh_peak_report()
        self._display_area_radial_profile(item.text(), area_data)
        self._schedule_session_save()
        self._report_area_status(item.text(), area_data)

    @staticmethod
    def _circle_points(cx: float, cy: float, r: float, n: int = 72):
        theta = np.linspace(0.0, 2.0 * np.pi, n)
        return cx + r * np.cos(theta), cy + r * np.sin(theta)

    def _clear_area_overlays(self) -> None:
        if not hasattr(self, "image_view"):
            return
        for overlay in self.area_overlays:
            for key in ('circle', 'label', 'center'):
                item = overlay.get(key)
                if item is not None:
                    self._remove_plot_item(item)
        self.area_overlays.clear()

    def _rebuild_area_overlays(self) -> None:
        """Redraw inactive areas as static dashed circles; the active one is the ROI."""
        if not hasattr(self, "image_view"):
            return
        self._clear_area_overlays()
        inactive_op = self._inactive_overlay_opacity()
        for idx in range(self.areas_dock.areas_list.count()):
            item = self.areas_dock.areas_list.item(idx)
            if item is None:
                continue
            area_data = item.data(Qt.ItemDataRole.UserRole) or {}
            cx = area_data.get('cx')
            cy = area_data.get('cy')
            r = area_data.get('radius_px')
            if None in (cx, cy, r):
                continue
            cx = float(cx)
            cy = float(cy)
            r = float(r)
            is_active = idx == self.active_area_index
            color = self._cut_color_from_data(area_data, idx)
            self.areas_dock.set_area_color(idx, color)

            circle = None
            center = None
            if not is_active:
                xs, ys = self._circle_points(cx, cy, r)
                circle = SelectableCutOverlayLine(
                    idx, self._on_area_overlay_clicked,
                    pen=pg.mkPen(color, width=1.8, style=Qt.PenStyle.DashLine),
                    x=xs, y=ys,
                )
                circle.setZValue(1.4)
                circle.setOpacity(inactive_op)
                self._add_plot_item(circle)
                center = self._create_overlay_marker(cx, cy, color, filled=True, size=6.0)
                if center is not None:
                    center.setOpacity(inactive_op)
                    self._bind_overlay_click(center, idx)

            label = pg.TextItem(text=f"A{idx + 1}", color=color)
            label.setPos(cx + r * 0.7 + 2, cy + r * 0.7 + 2)
            label.setZValue(3.0)
            label.setOpacity(0.95 if is_active else inactive_op)
            self._bind_overlay_click(label, idx)
            self._add_plot_item(label)

            self.area_overlays.append({'circle': circle, 'label': label, 'center': center})

    def _on_area_overlay_clicked(self, index: int) -> None:
        if 0 <= index < self.areas_dock.areas_list.count():
            self.areas_dock.areas_list.setCurrentRow(index)

    def _on_area_selected(self, row: int) -> None:
        """Promote the selected area to the editable ROI; others stay static."""
        if row < 0 or row >= self.areas_dock.areas_list.count():
            self.active_area_index = -1
            self._clear_active_area_roi()
            self._rebuild_area_overlays()
            return
        self.active_area_index = row
        item = self.areas_dock.areas_list.item(row)
        area_data = item.data(Qt.ItemDataRole.UserRole) if item is not None else None
        if isinstance(area_data, dict):
            self._build_active_area_roi(area_data)
            self._report_area_status(item.text(), area_data)
            self._display_area_radial_profile(item.text(), area_data)
        self._rebuild_area_overlays()

    def _active_area_item(self):
        """The QListWidgetItem + dict for the active area, or ``(None, None)``."""
        idx = self.active_area_index
        if idx < 0 or idx >= self.areas_dock.areas_list.count():
            return None, None
        item = self.areas_dock.areas_list.item(idx)
        data = item.data(Qt.ItemDataRole.UserRole) if item is not None else None
        if not isinstance(data, dict):
            return None, None
        return item, data

    def _on_area_autocenter_clicked(self) -> None:
        """Re-center the active circle on the peak (snap+walk), keeping its radius."""
        item, area_data = self._active_area_item()
        if item is None:
            return
        cx, cy = self._walk_area_center(float(area_data['cx']), float(area_data['cy']))
        area_data['cx'] = cx
        area_data['cy'] = cy
        self._recompute_area(area_data)  # background from the annulus at the fixed radius
        item.setData(Qt.ItemDataRole.UserRole, area_data)
        self._build_active_area_roi(area_data)
        self._rebuild_area_overlays()
        self._refresh_peak_report()
        self._display_area_radial_profile(item.text(), area_data)
        self._schedule_session_save()
        self._report_area_status(item.text(), area_data)

    def _on_area_trim_clicked(self) -> None:
        """Reset the active circle's radius to peak + small background, keeping center."""
        data = self.vm.get_data()
        item, area_data = self._active_area_item()
        if item is None or data is None:
            return
        cx = float(area_data['cx'])
        cy = float(area_data['cy'])
        res = expand_radius(data, cx, cy, r_max=self._area_r_max(cx, cy))
        area_data['radius_px'] = float(res.radius)
        self._fill_area_fit(area_data, res.raw, res.net, res.background, res.npix)
        item.setData(Qt.ItemDataRole.UserRole, area_data)
        self._build_active_area_roi(area_data)
        self._rebuild_area_overlays()
        self._refresh_peak_report()
        self._display_area_radial_profile(item.text(), area_data)
        self._schedule_session_save()
        self._report_area_status(item.text(), area_data)

    def _display_area_radial_profile(self, name: str, area_data: dict) -> None:
        """Show the active area's per-shell mean intensity vs radius in the profile dock.

        A radial line profile from the center outward: bright at the core, decaying to
        background. A cyan vertical line marks the chosen radius. X-axis is in 1/Å when
        the image is HKL-calibrated, else pixels.
        """
        data = self.vm.get_data()
        if data is None:
            return
        cx = float(area_data['cx'])
        cy = float(area_data['cy'])
        r = float(area_data['radius_px'])
        # Extend a bit past the circle so the tail into background is visible.
        r_max = min(self._area_r_max(cx, cy),
                    max(int(round(r * 1.8)) + self.AREA_BG_RING, int(r) + self.AREA_BG_RING))
        if r_max < 2:
            return
        m = shell_means(data, cx, cy, r_max)
        radii = np.arange(1, r_max + 1, dtype=float)
        finite = np.isfinite(m)
        if not finite.any():
            return
        radii = radii[finite]
        m = m[finite]

        geom = self.vm.get_slice_geometry()
        inv_ang_per_px = None
        if geom is not None:
            try:
                _, _, inv_ang_per_px = geom.pixel_step_hkl()
            except Exception:
                inv_ang_per_px = None
        if inv_ang_per_px:
            x = radii * inv_ang_per_px
            r_x = r * inv_ang_per_px
            x_label = "Radius (1/Å)"
        else:
            x = radii
            r_x = r
            x_label = "Radius (px)"

        fit_x = [r_x, r_x]
        fit_y = [float(np.min(m)), float(np.max(m))]
        self.cut_profile_dock.update_cut_plot(
            x, m, x_label, title=f"{name} radial profile", fit_x=fit_x, fit_y=fit_y,
        )

    def _on_delete_area_clicked(self) -> None:
        row = self.areas_dock.areas_list.currentRow()
        if row < 0:
            return
        self._clear_active_area_roi()
        self.active_area_index = -1
        self.areas_dock.remove_current_area()
        # Numbers are stable identifiers, not positions: leave the remaining
        # areas' labels (and any custom names) untouched after a deletion.
        self._rebuild_area_overlays()
        self._refresh_peak_report()
        self._schedule_session_save()

    # -- Area session persistence --------------------------------------
    def _collect_current_areas(self) -> list[dict]:
        areas: list[dict] = []
        widget = self.areas_dock.areas_list
        for row in range(widget.count()):
            item = widget.item(row)
            data = item.data(Qt.ItemDataRole.UserRole)
            if isinstance(data, dict):
                areas.append(dict(data))
        return areas

    def _store_current_file_areas(self) -> None:
        if self.current_filepath:
            self._file_areas[self.current_filepath] = self._collect_current_areas()

    def _restore_file_areas(self, path: str) -> None:
        """Repopulate the areas list for ``path`` (no active ROI until selected)."""
        self._clear_active_area_roi()
        self.active_area_index = -1
        block = self.areas_dock.areas_list.blockSignals(True)
        self.areas_dock.clear_areas_list()
        stored = [dict(a) for a in self._file_areas.get(path, [])]
        self._ensure_numbers(stored)
        for area_data in stored:
            self.areas_dock.add_area_to_list(self._area_label(area_data), area_data)
        self.areas_dock.areas_list.setCurrentRow(-1)
        self.areas_dock.areas_list.blockSignals(block)
        self._rebuild_area_overlays()

    def _create_cut_from_markers(self) -> None:
        """Create and compute a cut from the two placed markers."""
        if len(self.cut_markers) != 2:
            return
        
        x1, y1 = self.cut_markers[0].get_data_pos()
        x2, y2 = self.cut_markers[1].get_data_pos()
        
        # Draw line between markers
        pen = pg.mkPen('r', width=2, style=Qt.PenStyle.DashLine)
        self.cut_line = DraggableCutLine(
            self.image_view.getView(),
            on_dragged=self._on_cut_line_dragged,
            on_clicked=self._on_active_cut_line_clicked,
            pen=pen,
        )
        self.cut_line.setData([x1, x2], [y1, y2])
        self._add_plot_item(self.cut_line)
        
        # Store current cut coordinates
        self.current_cut_coords = (x1, y1, x2, y2)
        
        # Compute and display the cut
        self._compute_and_display_cut()
        
        # Exit cut mode
        self.cut_mode_active = False
        self.cuts_dock.make_cut_btn.setText("Make Cut")
        self._remove_preview_line()
        self._set_crosshair_visible(False)
        self._set_viewbox_menu_enabled(True)
        
        # Add to cuts list
        new_index = self.cuts_dock.cuts_list.count()
        cut_color = self._cut_color_for_index(new_index)
        cut_data = {
            'num': self._next_number(self.cuts_dock.cuts_list),
            'name': '',
            'x1': x1, 'y1': y1, 'x2': x2, 'y2': y2,
            'bin_size': self.cuts_dock.get_bin_size(),
            'step_size': self.cuts_dock.get_step_size(),
            'units': self.cuts_dock.get_units(),
            'color': cut_color.name(),
            'fix_horizontal': self.fix_horizontal,
            'fix_vertical': self.fix_vertical,
            'fix_longitudinal': self.fix_longitudinal,
            'fix_transverse': self.fix_transverse,
            'fix_u': self.fix_u,
            'fix_v': self.fix_v,
        }
        cut_name = self._cut_label(cut_data)
        self.cuts_dock.add_cut_to_list(cut_name, cut_data)
        self.cuts_dock.set_cut_color(new_index, cut_color)
        self.active_cut_index = new_index
        self._style_active_cut_line()
        self._apply_active_marker_styles()
        self._update_active_center_marker()
        self.cuts_dock.set_endpoints_enabled(self.vm.has_hkl())
        self._update_endpoint_fields()

        self.status_label.setText(f"Cut created: {cut_name}. Drag Start/End markers to refine or adjust parameters.")
        # Placement finished: overlays pop back from the dimmed level to normal.
        self._refresh_all_overlays()
        self._update_view_mouse_mode()
        self._refresh_peak_report()
        self._schedule_session_save()
    
    def _refresh_hkl_ui(self) -> None:
        """Sync HKL-dependent controls to the freshly loaded file's calibration."""
        has_hkl = self.vm.has_hkl()
        self.cuts_dock.set_hkl_available(has_hkl)
        self.cuts_dock.set_lt_available(has_hkl)
        labels = self.vm.format_axis_labels()
        if labels:
            self.cuts_dock.set_axis_lock_labels(labels.get('x'), labels.get('y'))
        else:
            self.cuts_dock.set_axis_lock_labels(None, None)

        # U/V crystal-axis locks: need HKL calibration *and* a single fixed index.
        geom = self.vm.get_slice_geometry() if has_hkl else None
        axes = geom.inplane_axis_dirs() if geom is not None else None
        self.cuts_dock.set_uv_available(axes is not None)
        if axes is not None:
            _, _, u_index, v_index = axes
            self.cuts_dock.set_uv_labels('HKL'[u_index], 'HKL'[v_index])
        else:
            self.cuts_dock.set_uv_labels(None, None)

        self.cuts_dock.set_endpoints_enabled(has_hkl and self.active_cut_index >= 0)

    def _active_rlu_per_pixel(self) -> tuple[float, float]:
        """Return ``(rlu_per_px_parallel, rlu_per_px_perp)`` for the active cut.

        Falls back to the image-X (parallel) / image-Y (perpendicular) axes when no
        cut is active, so unit conversions still have a sensible basis.
        """
        geom = self.vm.get_slice_geometry()
        if geom is None:
            return 0.0, 0.0
        if self.current_cut_coords is not None:
            x1, y1, x2, y2 = self.current_cut_coords
            dx, dy = x2 - x1, y2 - y1
            length = float(np.hypot(dx, dy))
            if length >= 1e-9:
                ux, uy = dx / length, dy / length
                # For a U/V lock the box width runs along the conjugate crystal
                # axis, so measure the perpendicular r.l.u. step along it.
                perp = self._conjugate_axis_dir() or (-uy, ux)
                return (
                    geom.rlu_per_pixel_along(ux, uy),
                    geom.rlu_per_pixel_along(perp[0], perp[1]),
                )
        return geom.rlu_per_pixel_along(1.0, 0.0), geom.rlu_per_pixel_along(0.0, 1.0)

    def _entered_bin_step_pixels(self, x1: float, y1: float, x2: float, y2: float) -> tuple[float, float]:
        """Convert the entered bin/step to pixels for the integration core."""
        bin_val = self.cuts_dock.get_bin_size()
        step_val = self.cuts_dock.get_step_size()
        if self.cuts_dock.get_units() != "hkl":
            return bin_val, step_val
        geom = self.vm.get_slice_geometry()
        if geom is None:
            return bin_val, step_val
        dx, dy = x2 - x1, y2 - y1
        length = float(np.hypot(dx, dy))
        if length < 1e-9:
            return bin_val, step_val
        ux, uy = dx / length, dy / length
        # A U/V lock bins across the conjugate crystal axis; convert the entered
        # r.l.u. bin width against that (oblique) direction, not pixel-perp.
        perp = self._conjugate_axis_dir() or (-uy, ux)
        rlu_par = geom.rlu_per_pixel_along(ux, uy)
        rlu_perp = geom.rlu_per_pixel_along(perp[0], perp[1])
        step_px = step_val / rlu_par if rlu_par > 0 else step_val
        bin_px = bin_val / rlu_perp if rlu_perp > 0 else bin_val
        return bin_px, step_px

    def _on_units_changed(self, mode: str) -> None:
        """User toggled the pixels<->HKL units; convert values and recompute."""
        rlu_par, rlu_perp = self._active_rlu_per_pixel()
        bin_val = self.cuts_dock.get_bin_size()
        step_val = self.cuts_dock.get_step_size()
        if rlu_par > 0 and rlu_perp > 0:
            if mode == "hkl":
                bin_val, step_val = bin_val * rlu_perp, step_val * rlu_par
            else:
                bin_val, step_val = bin_val / rlu_perp, step_val / rlu_par
        self.cuts_dock.apply_unit_mode(mode, bin_val, step_val)
        self.cuts_dock.set_endpoints_enabled(self.vm.has_hkl() and self.active_cut_index >= 0)
        if self.active_cut_index >= 0:
            self._persist_active_cut_units()
            self._update_endpoint_fields()
            self._compute_and_display_cut()

    def _persist_active_cut_units(self) -> None:
        """Save the current unit mode + entered values to the active cut item."""
        current_item = self.cuts_dock.cuts_list.currentItem()
        if current_item is None:
            return
        cut_data = current_item.data(Qt.ItemDataRole.UserRole) or {}
        cut_data.update({
            'units': self.cuts_dock.get_units(),
            'bin_size': self.cuts_dock.get_bin_size(),
            'step_size': self.cuts_dock.get_step_size(),
        })
        current_item.setData(Qt.ItemDataRole.UserRole, cut_data)
        self._schedule_session_save()

    def _update_endpoint_fields(self) -> None:
        """Reflect the active cut's endpoints in the HKL entry fields."""
        if self.cuts_dock.get_units() != "hkl":
            return
        geom = self.vm.get_slice_geometry()
        if geom is None or self.current_cut_coords is None:
            return
        x1, y1, x2, y2 = self.current_cut_coords
        self.cuts_dock.set_endpoint_fields(
            geom.pixel_to_hkl(x1, y1),
            geom.pixel_to_hkl(x2, y2),
        )

    def _on_apply_hkl_endpoints(self) -> None:
        """Move the active cut's markers to the HKL coordinates in the entry fields."""
        if self.active_cut_index < 0 or len(self.cut_markers) != 2:
            self.status_label.setText("Create or select a cut before setting HKL endpoints.")
            return
        geom = self.vm.get_slice_geometry()
        if geom is None:
            return
        start_hkl, end_hkl = self.cuts_dock.get_endpoint_fields()
        xs, ys, oop_s = geom.hkl_to_pixel(start_hkl)
        xe, ye, oop_e = geom.hkl_to_pixel(end_hkl)

        prev_suppress = self._suppress_marker_callback
        self._suppress_marker_callback = True
        try:
            self.cut_markers[0].set_data_pos(xs, ys)
            self.cut_markers[1].set_data_pos(xe, ye)
        finally:
            self._suppress_marker_callback = prev_suppress
        self._on_marker_moved(None)

        worst = max(oop_s, oop_e)
        if worst > 1e-3:
            self.status_label.setText(
                f"Endpoints set from HKL (up to {worst:.3g} 1/Å off-plane; snapped into the slice)."
            )
        else:
            self.status_label.setText("Endpoints set from HKL.")

    def _compute_and_display_cut(self) -> None:
        """Compute the cut profile and update the display."""
        if self.current_cut_coords is None:
            return
        
        x1, y1, x2, y2 = self.current_cut_coords
        # bin/step are entered in the active unit mode (pixels or r.l.u.); the
        # integration core is pixel-native, so convert once here.
        bin_size, step_size = self._entered_bin_step_pixels(x1, y1, x2, y2)

        # A U/V-locked cut bins across the conjugate crystal axis (oblique box).
        perp_dir = self._conjugate_axis_dir()

        # Compute cut using ViewModel
        bin_numbers, intensities = self.vm.compute_cut(
            x1, y1, x2, y2, bin_size, step_size, perp_dir
        )

        # Update the cut plot with a Smart-HKL x-axis when calibration is available,
        # otherwise fall back to the raw bin-number axis.
        axis = self.vm.format_cut_axis(x1, y1, x2, y2, step_size)
        if axis is not None and len(axis["x"]) == len(intensities):
            self.cut_profile_dock.update_cut_plot(
                axis["x"], intensities, axis["label"], axis["title"]
            )
        else:
            self.cut_profile_dock.update_cut_plot(bin_numbers, intensities)

        # Update visual representation of integration boxes
        self._update_cut_boxes_visualization(x1, y1, x2, y2, bin_size, step_size)

        # Center 'X' tracks the midpoint on every recompute (drag/param change).
        self._update_active_center_marker()

    # ------------------------------------------------------------------
    # Auto-centerer
    # ------------------------------------------------------------------
    def _sample_profile(self, x1, y1, x2, y2, bin_px, step_px):
        """Return ``(t, intensities, ux, uy, line_len)`` for an arbitrary cut.

        ``t`` is distance-along-line (pixels) at each profile sample; ``(ux, uy)``
        is the cut's unit direction. Returns ``None`` if the endpoints are
        degenerate or the profile is empty. State-free — used by both the active
        auto-center path and the multi-peak/autocut tools.
        """
        dx, dy = x2 - x1, y2 - y1
        line_len = float(np.hypot(dx, dy))
        if line_len < 1e-6:
            return None
        ux, uy = dx / line_len, dy / line_len
        bin_numbers, intensities = self.vm.compute_cut(x1, y1, x2, y2, bin_px, step_px)
        if len(bin_numbers) == 0:
            return None
        t = (np.asarray(bin_numbers, dtype=float) + 0.5) * step_px
        return t, np.asarray(intensities, dtype=float), ux, uy, line_len

    def _sample_active_profile(self, step_px: float):
        """Sample the active cut's profile (thin wrapper over ``_sample_profile``)."""
        if self.current_cut_coords is None:
            return None
        x1, y1, x2, y2 = self.current_cut_coords
        bin_px, _ = self._entered_bin_step_pixels(x1, y1, x2, y2)
        return self._sample_profile(x1, y1, x2, y2, bin_px, step_px)

    def _autocenter_endpoints(self, x1, y1, x2, y2, bin_px, step_px):
        """Fit the peak under a cut and return recentered/trimmed endpoints + fit.

        Returns ``(new_coords, PeakFit)`` where ``new_coords`` is
        ``(nx1, ny1, nx2, ny2)`` centered on the fitted peak and trimmed to
        ~6x FWHM (clamped to image bounds), or ``None`` when no peak stands out
        (degenerate, too few points, poor fit, or flat/noise region). No UI or
        active-cut state is touched, so the caller decides how to apply it.
        """
        line_len = float(np.hypot(x2 - x1, y2 - y1))
        if line_len < 1e-6:
            return None
        # Fit on a fine, fit-only sampling so even coarse cuts have enough points.
        step_fit = min(max(line_len / 128.0, 0.5), max(step_px, 0.5))
        sample = self._sample_profile(x1, y1, x2, y2, bin_px, step_fit)
        if sample is None:
            return None
        t, intensities, ux, uy, line_len = sample
        if t.size < self.AUTO_CENTER_MIN_POINTS:
            return None

        fit = fit_pseudo_voigt(t, intensities)
        if not fit.ok or not (0.0 <= fit.center <= line_len) or fit.fwhm <= 0:
            return None
        # Reject flat/noise regions: the peak must stand clear of the profile noise.
        if not peak_stands_out(intensities, fit.height):
            return None

        # Recenter on the fitted peak and trim to ~2*half*FWHM total.
        cx = x1 + fit.center * ux
        cy = y1 + fit.center * uy
        half = min(max(self.AUTO_CENTER_HALF_FWHM * fit.fwhm, 2.0 * step_px), line_len / 2.0)
        width, height = self.vm.image_size

        def _clamp(x, y):
            return (min(max(x, 0.0), width - 1.0), min(max(y, 0.0), height - 1.0))

        nx1, ny1 = _clamp(cx - half * ux, cy - half * uy)
        nx2, ny2 = _clamp(cx + half * ux, cy + half * uy)
        return (nx1, ny1, nx2, ny2), fit

    @contextmanager
    def _busy(self, message: str):
        """Show a wait cursor + status message and force it to paint before blocking work.

        Fits run synchronously on the Qt main thread, so a plain ``setText`` never
        repaints until the fit is already over. ``processEvents`` flushes the paint
        first, so the user sees the "working" signal before the window freezes; the
        cursor is always restored on exit.
        """
        self.status_label.setText(message)
        QApplication.setOverrideCursor(QCursor(Qt.CursorShape.WaitCursor))
        try:
            QApplication.processEvents()
            yield
        finally:
            QApplication.restoreOverrideCursor()

    def _on_auto_center_clicked(self) -> None:
        """Fit the peak under the active cut and recenter/trim the cut onto it."""
        if self.active_cut_index < 0 or len(self.cut_markers) != 2 or self.current_cut_coords is None:
            self.status_label.setText("Select or create a cut over a peak before auto-centering.")
            return

        with self._busy("⏳ ACIDD is auto-centering the cut…"):
            x1, y1, x2, y2 = self.current_cut_coords
            bin_px, step_px = self._entered_bin_step_pixels(x1, y1, x2, y2)
            result = self._autocenter_endpoints(x1, y1, x2, y2, bin_px, step_px)
            if result is None:
                self.status_label.setText("Auto-center: no peak stands out here; cut unchanged.")
                return
            (nx1, ny1, nx2, ny2), fit = result

            prev_suppress = self._suppress_marker_callback
            self._suppress_marker_callback = True
            try:
                self.cut_markers[0].set_data_pos(nx1, ny1)
                self.cut_markers[1].set_data_pos(nx2, ny2)
            finally:
                self._suppress_marker_callback = prev_suppress
            self._on_marker_moved(None)

            self._store_cut_fit(self.active_cut_index, (nx1, ny1, nx2, ny2), fit)
            self._display_active_cut_fit(note_estimate=(fit.method == "estimate"), fit=fit)
            self._refresh_peak_report()

    def _on_fit_cut_clicked(self) -> None:
        """Fit the peak inside the active cut and record it, without moving the cut."""
        if self.active_cut_index < 0 or len(self.cut_markers) != 2 or self.current_cut_coords is None:
            self.status_label.setText("Select or create a cut over a peak before fitting.")
            return

        with self._busy("⏳ ACIDD is fitting the cut…"):
            x1, y1, x2, y2 = self.current_cut_coords
            bin_px, step_px = self._entered_bin_step_pixels(x1, y1, x2, y2)
            result = self._autocenter_endpoints(x1, y1, x2, y2, bin_px, step_px)
            if result is None:
                self.status_label.setText("Fit Cut: no peak stands out here; cut unchanged.")
                return
            fit_coords, fit = result  # midpoint(fit_coords) is the fitted peak center

            # Leave the cut geometry (markers / list item x1..y2) exactly where it is;
            # only record and report the fitted peak.
            self._store_cut_fit(self.active_cut_index, fit_coords, fit)
            self._display_active_cut_fit(
                note_estimate=(fit.method == "estimate"), center_coords=fit_coords, fit=fit
            )
            self._refresh_peak_report()

    @staticmethod
    def _fit_from_stored(stored: dict) -> PeakFit | None:
        """Rebuild a :class:`PeakFit` from a stored ``'fit'`` dict, or None.

        Returns None when the dict predates ``center_t`` (or lacks a core param),
        so the caller falls back to a one-off refit.
        """
        if not isinstance(stored, dict):
            return None
        try:
            return PeakFit(
                center=float(stored['center_t']),
                height=float(stored['height']),
                fwhm=float(stored['fwhm']),
                eta=float(stored['eta']),
                background=float(stored['background']),
                ok=True,
                method=str(stored.get('method', 'pseudo_voigt')),
                center_err=float(stored.get('center_err', float('nan'))),
                height_err=float(stored.get('height_err', float('nan'))),
                fwhm_err=float(stored.get('fwhm_err', float('nan'))),
                eta_err=float(stored.get('eta_err', float('nan'))),
                background_err=float(stored.get('background_err', float('nan'))),
            )
        except (KeyError, TypeError, ValueError):
            return None

    def _display_active_cut_fit(self, note_estimate: bool = False, center_coords=None,
                                fit: PeakFit | None = None) -> None:
        """Overlay the active cut's fit on the profile, reusing stored params.

        The overlay must line up with the drawn profile (the cut's own step) in both
        width and amplitude, since integrated intensity scales with the step. The
        profile is always re-sampled (cheap), but the fit itself is reused: a passed
        ``fit`` (from a just-run Fit/Auto-center), else rebuilt from the active cut's
        stored ``'fit'`` dict, and only refit as a last resort (e.g. old sessions).
        """
        if self.current_cut_coords is None:
            return
        x1, y1, x2, y2 = self.current_cut_coords
        bin_px, step_px = self._entered_bin_step_pixels(x1, y1, x2, y2)
        sample = self._sample_active_profile(step_px)
        if sample is None:
            return
        t, intensities, _, _, _ = sample
        if fit is None and 0 <= self.active_cut_index < self.cuts_dock.cuts_list.count():
            item = self.cuts_dock.cuts_list.item(self.active_cut_index)
            data = item.data(Qt.ItemDataRole.UserRole) if item is not None else None
            if isinstance(data, dict):
                fit = self._fit_from_stored(data.get('fit'))
        if fit is None:
            fit = fit_pseudo_voigt(t, intensities)

        # Overlay the fitted model, mapped onto whatever x-axis the profile uses.
        axis = self.vm.format_cut_axis(x1, y1, x2, y2, step_px)
        if axis is not None and len(axis["x"]) == len(intensities):
            display_x, x_label, title = np.asarray(axis["x"], dtype=float), axis["label"], axis["title"]
        else:
            display_x = np.arange(len(intensities), dtype=float)
            x_label, title = "Bin Number", "Integrated Intensity"

        fit_x = fit_y = None
        if fit.ok and t.size >= 2:
            t_dense = np.linspace(float(t.min()), float(t.max()), 240)
            fit_y = fit.curve(t_dense)
            fit_x = np.interp(t_dense, t, display_x)
        self.cut_profile_dock.update_cut_plot(display_x, intensities, x_label, title, fit_x=fit_x, fit_y=fit_y)

        # Report the peak center (HKL when calibrated) + integrated intensity.
        # ``center_coords`` (fitted peak endpoints) overrides the cut midpoint so a
        # Fit Cut reports the fitted peak location rather than the unmoved cut's center.
        if center_coords is not None:
            fx1, fy1, fx2, fy2 = center_coords
            cx, cy = (fx1 + fx2) / 2.0, (fy1 + fy2) / 2.0
        else:
            cx, cy = (x1 + x2) / 2.0, (y1 + y2) / 2.0
        geom = self.vm.get_slice_geometry()
        if geom is not None:
            h, k, l = geom.pixel_to_hkl(cx, cy)
            where = f"HKL=({h:.4f}, {k:.4f}, {l:.4f})"
        else:
            where = f"pixel=({cx:.1f}, {cy:.1f})"
        integrated = pseudo_voigt_area(fit.height, fit.fwhm, fit.eta)
        suffix = " [estimate — scipy unavailable/weak peak]" if note_estimate else ""
        verb = "Fitted peak" if center_coords is not None else "Auto-centered on peak"
        self.status_label.setText(
            f"{verb}: {where}, integrated={integrated:.3g}, "
            f"height={fit.height:.3g}, FWHM={fit.fwhm:.3g}px{suffix}"
        )

    # ------------------------------------------------------------------
    # Peak fit storage + report
    # ------------------------------------------------------------------
    def _store_cut_fit(self, index: int, coords, fit) -> None:
        """Attach a fit summary to the cut at ``index`` (persists via the session).

        The summary is written into the cut's data dict under ``'fit'`` so it
        round-trips through the session and feeds the peak report.
        """
        if index < 0 or index >= self.cuts_dock.cuts_list.count():
            return
        item = self.cuts_dock.cuts_list.item(index)
        if item is None:
            return
        data = item.data(Qt.ItemDataRole.UserRole)
        if not isinstance(data, dict):
            return
        x1, y1, x2, y2 = coords
        cx, cy = (x1 + x2) / 2.0, (y1 + y2) / 2.0
        geom = self.vm.get_slice_geometry()
        center_hkl = None
        if geom is not None:
            h, k, l = geom.pixel_to_hkl(cx, cy)
            center_hkl = [float(h), float(k), float(l)]
        direction, angle_deg = self._cut_direction(data, coords)
        data['fit'] = {
            'center_px': [float(cx), float(cy)],
            'center_hkl': center_hkl,
            'center_t': float(fit.center),  # peak center along the cut (px); rebuilds the overlay
            'direction': direction,
            'angle_deg': angle_deg,
            'integrated': float(pseudo_voigt_area(fit.height, fit.fwhm, fit.eta)),
            'height': float(fit.height),
            'fwhm': float(fit.fwhm),
            'eta': float(fit.eta),
            'background': float(fit.background),
            'center_err': float(fit.center_err),
            'height_err': float(fit.height_err),
            'fwhm_err': float(fit.fwhm_err),
            'eta_err': float(fit.eta_err),
            'background_err': float(fit.background_err),
            'method': fit.method,
        }
        item.setData(Qt.ItemDataRole.UserRole, data)
        self._schedule_session_save()

    def _peak_report_row(self, num: int, name: str, fit: dict | None) -> dict:
        """Build one display row (all strings) for the peak-report table."""
        if not isinstance(fit, dict):
            return {
                'num': str(num), 'name': name, 'center': '—', 'direction': '—',
                'integrated': '—', 'radius': '—', 'raw': '—', 'background': '—',
                'height': '—', 'fwhm': '—', 'eta': '—', 'method': '—',
            }
        hkl = fit.get('center_hkl')
        if hkl is not None:
            center = f"({hkl[0]:.4f}, {hkl[1]:.4f}, {hkl[2]:.4f})"
        else:
            px = fit.get('center_px') or (float('nan'), float('nan'))
            center = f"px ({px[0]:.1f}, {px[1]:.1f})"
        return {
            'num': str(num),
            'name': name,
            'center': center,
            'direction': str(fit.get('direction', '—')),
            'integrated': f"{fit.get('integrated', float('nan')):.4g}",
            'radius': '—',  # 1-D cut: no circle radius
            'raw': '—',
            'background': f"{fit.get('background', float('nan')):.4g}",
            'height': f"{fit.get('height', float('nan')):.4g}",
            'fwhm': f"{fit.get('fwhm', float('nan')):.4g}",
            'eta': f"{fit.get('eta', float('nan')):.3f}",
            'method': str(fit.get('method', '')),
        }

    def _area_report_row(self, num: int, name: str, fit: dict | None) -> dict:
        """Build one display row for an integrated-area circle."""
        if not isinstance(fit, dict):
            return {
                'num': str(num), 'name': name, 'center': '—', 'direction': '—',
                'integrated': '—', 'radius': '—', 'raw': '—', 'background': '—',
                'height': '—', 'fwhm': '—', 'eta': '—', 'method': 'area',
            }
        hkl = fit.get('center_hkl')
        if hkl is not None:
            center = f"({hkl[0]:.4f}, {hkl[1]:.4f}, {hkl[2]:.4f})"
        else:
            px = fit.get('center_px') or (float('nan'), float('nan'))
            center = f"px ({px[0]:.1f}, {px[1]:.1f})"
        rr = fit.get('radius_recip')
        radius = f"{rr:.4g}" if rr is not None else f"{fit.get('radius_px', float('nan')):.1f}px"
        height = fit.get('height')
        height_s = f"{height:.4g}" if height is not None else '—'
        return {
            'num': str(num),
            'name': name,
            'center': center,
            'direction': '—',  # areas are circles: no direction
            'integrated': f"{fit.get('net', float('nan')):.4g}",
            'radius': radius,
            'raw': f"{fit.get('raw', float('nan')):.4g}",
            'background': f"{fit.get('background', float('nan')):.4g}",
            'height': height_s,
            'fwhm': '—',
            'eta': '—',
            'method': str(fit.get('method', 'area')),
        }

    def _refresh_peak_report(self) -> None:
        """Rebuild the peak-report table from each cut's stored fit, if the dock exists."""
        dock = getattr(self, 'peak_report_dock', None)
        if dock is None:
            return
        rows = []
        for idx in range(self.cuts_dock.cuts_list.count()):
            item = self.cuts_dock.cuts_list.item(idx)
            if item is None:
                continue
            data = item.data(Qt.ItemDataRole.UserRole)
            fit = data.get('fit') if isinstance(data, dict) else None
            num = data.get('num', idx + 1) if isinstance(data, dict) else idx + 1
            name = (str(data.get('name') or '') if isinstance(data, dict) else '') or f"Cut {num}"
            rows.append(self._peak_report_row(num, name, fit))
        areas_dock = getattr(self, 'areas_dock', None)
        if areas_dock is not None:
            for idx in range(areas_dock.areas_list.count()):
                item = areas_dock.areas_list.item(idx)
                if item is None:
                    continue
                data = item.data(Qt.ItemDataRole.UserRole)
                fit = data.get('fit') if isinstance(data, dict) else None
                num = data.get('num', idx + 1) if isinstance(data, dict) else idx + 1
                name = (str(data.get('name') or '') if isinstance(data, dict) else '') or f"Area {num}"
                rows.append(self._area_report_row(num, name, fit))
        dock.update_rows(rows)

    def _rename_list_item(self, list_widget, row: int, label_fn) -> None:
        """Prompt for a new custom name on the item at ``row`` and relabel it.

        The stable ``num`` is preserved and shown in the prompt; only the ``name``
        changes. Refreshes the report and schedules a session save.
        """
        item = list_widget.item(row)
        if item is None:
            return
        data = item.data(Qt.ItemDataRole.UserRole)
        if not isinstance(data, dict):
            return
        num = data.get('num')
        prompt = f"Name for #{num}:" if num is not None else "Name:"
        text, ok = QInputDialog.getText(
            self, "Rename", prompt, text=str(data.get('name') or '')
        )
        if not ok:
            return
        data['name'] = text.strip()
        # Write the dict back: item.data() may hand back a copy, so mutating it in
        # place is not guaranteed to reach the stored payload (report + session save
        # both re-read it from UserRole).
        item.setData(Qt.ItemDataRole.UserRole, data)
        item.setText(label_fn(data))
        self._refresh_peak_report()
        self._schedule_session_save()

    def _on_rename_cut_requested(self, row: int) -> None:
        self._rename_list_item(self.cuts_dock.cuts_list, row, self._cut_label)

    def _on_rename_area_requested(self, row: int) -> None:
        self._rename_list_item(self.areas_dock.areas_list, row, self._area_label)

    def _on_report_rename_requested(self, row: int) -> None:
        """Map a report-table row (cuts listed first, then areas) to its list item."""
        cut_count = self.cuts_dock.cuts_list.count()
        if row < cut_count:
            self._on_rename_cut_requested(row)
        else:
            self._on_rename_area_requested(row - cut_count)

    def _on_export_report_csv(self) -> None:
        """Write the peak report (raw numeric fit values) to a CSV file.

        Includes both 1-D cut fits and 2-D integrated-area circles; the ``kind``
        column distinguishes them and area-only fields (radius/raw) stay blank for
        cuts while cut-only fields (fwhm/eta) stay blank for areas.
        """
        # Walk cuts then areas in the SAME order the report table is built
        # (_refresh_peak_report), tracking each item's report-table row so a row
        # selection can be mapped back to its fit. Unfitted items still advance the
        # row counter (they occupy a table row) but are not exportable.
        fitted = []  # (report_row, kind, num, name, fit)
        report_row = 0
        for kind, list_widget in (("cut", self.cuts_dock.cuts_list),
                                  ("area", self.areas_dock.areas_list)):
            for idx in range(list_widget.count()):
                item = list_widget.item(idx)
                if item is None:
                    continue
                data = item.data(Qt.ItemDataRole.UserRole)
                fit = data.get('fit') if isinstance(data, dict) else None
                if isinstance(fit, dict):
                    num = data.get('num', idx + 1)
                    name = str(data.get('name') or '')
                    fitted.append((report_row, kind, num, name, fit))
                report_row += 1
        if not fitted:
            self.status_label.setText("Peak report: nothing fitted to export. Auto-center a cut or integrate an area first.")
            return

        # If several rows are selected, ask whether to export all or just those.
        selected = set(self.peak_report_dock.selected_rows())
        selected_fitted = [f for f in fitted if f[0] in selected]
        if len(selected) >= 2 and selected_fitted and len(selected_fitted) < len(fitted):
            box = QMessageBox(self)
            box.setWindowTitle("Export Peak Report")
            box.setText(f"Export all {len(fitted)} rows, or only the "
                        f"{len(selected_fitted)} selected?")
            all_btn = box.addButton("Export All", QMessageBox.ButtonRole.AcceptRole)
            sel_btn = box.addButton("Export Selected", QMessageBox.ButtonRole.AcceptRole)
            box.addButton(QMessageBox.StandardButton.Cancel)
            box.setDefaultButton(sel_btn)
            box.exec()
            clicked = box.clickedButton()
            if clicked is sel_btn:
                fitted = selected_fitted
            elif clicked is not all_btn:
                return  # cancelled

        default_name = "peak_report.csv"
        if self.current_filepath:
            default_name = os.path.splitext(os.path.basename(self.current_filepath))[0] + "_peaks.csv"
        # Reopen in the last export folder if we have one; else next to the loaded file.
        start_dir = self.app_config.last_export_dir
        if not start_dir and self.current_filepath:
            start_dir = os.path.dirname(self.current_filepath)
        default_path = os.path.join(start_dir, default_name) if start_dir else default_name
        path, _ = QFileDialog.getSaveFileName(
            self, "Export Peak Report", default_path, "CSV files (*.csv);;All files (*)"
        )
        if not path:
            return
        self.app_config.last_export_dir = os.path.dirname(path)
        self._schedule_session_save()

        def blank_nan(v):
            """Write '' for missing/non-finite values instead of the literal 'nan'."""
            try:
                return "" if v is None or not np.isfinite(float(v)) else v
            except (TypeError, ValueError):
                return "" if v is None else v

        header = [
            "kind", "num", "name", "direction", "angle_deg",
            "H", "K", "L", "center_px_x", "center_px_y", "center_err_xunit",
            "integrated", "integrated_err",
            "radius_recip_invA", "radius_px", "raw",
            "height", "height_err", "fwhm_px", "fwhm_err",
            "eta", "eta_err", "background", "background_err", "method",
        ]
        try:
            with open(path, "w", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                writer.writerow(header)
                for _report_row, kind, num, name, fit in fitted:
                    hkl = fit.get("center_hkl")
                    px = fit.get("center_px") or (float("nan"), float("nan"))
                    integrated = fit.get("net", fit.get("integrated", ""))
                    # Integrated error: areas carry a Poisson 'net_err'; peak-area
                    # error for cuts has no closed form, so it stays blank.
                    integrated_err = blank_nan(fit.get("net_err", ""))
                    writer.writerow([
                        kind, num, name,
                        fit.get("direction", ""), blank_nan(fit.get("angle_deg", "")),
                        "" if hkl is None else hkl[0],
                        "" if hkl is None else hkl[1],
                        "" if hkl is None else hkl[2],
                        px[0], px[1], blank_nan(fit.get("center_err", "")),
                        integrated, integrated_err,
                        fit.get("radius_recip", ""), fit.get("radius_px", ""),
                        fit.get("raw", ""),
                        fit.get("height", ""), blank_nan(fit.get("height_err", "")),
                        fit.get("fwhm", ""), blank_nan(fit.get("fwhm_err", "")),
                        fit.get("eta", ""), blank_nan(fit.get("eta_err", "")),
                        fit.get("background", ""), blank_nan(fit.get("background_err", "")),
                        fit.get("method", ""),
                    ])
        except OSError as exc:
            QMessageBox.warning(self, "Export failed", f"Could not write the CSV file:\n{exc}")
            return
        self.status_label.setText(f"Peak report exported: {os.path.basename(path)} ({len(fitted)} rows).")

    # ------------------------------------------------------------------
    # Programmatic cut creation (multi-peak split / autocut)
    # ------------------------------------------------------------------
    def _current_cut_template(self) -> dict:
        """Default cut parameters (bin/step/units/locks) from the current UI state."""
        return {
            'bin_size': self.cuts_dock.get_bin_size(),
            'step_size': self.cuts_dock.get_step_size(),
            'units': self.cuts_dock.get_units(),
            'fix_horizontal': self.fix_horizontal,
            'fix_vertical': self.fix_vertical,
            'fix_longitudinal': self.fix_longitudinal,
            'fix_transverse': self.fix_transverse,
            'fix_u': self.fix_u,
            'fix_v': self.fix_v,
        }

    def _add_fitted_cut(self, coords, template: dict, fit, name: str | None = None) -> int:
        """Add a new cut at ``coords`` inheriting ``template``'s params, with a stored fit.

        Returns the new cut's row index. Adding the cut selects it (via the list's
        ``currentRowChanged``), which builds its markers and profile through the
        normal selection path; the fit summary is attached afterwards.
        """
        # An L/T-locked source (e.g. Split Peaks) spawns cuts at new centres along
        # the parent line; rotate each onto the L/T direction at its own centre so
        # the lock is honoured. The fitted peak sits at the centre, which is fixed.
        if (
            template.get('fix_longitudinal') or template.get('fix_transverse')
            or template.get('fix_u') or template.get('fix_v')
        ):
            coords = self._lt_reorient_coords(
                coords,
                fix_long=bool(template.get('fix_longitudinal')),
                fix_trans=bool(template.get('fix_transverse')),
                fix_u=bool(template.get('fix_u')),
                fix_v=bool(template.get('fix_v')),
            )
        x1, y1, x2, y2 = coords
        new_index = self.cuts_dock.cuts_list.count()
        color = self._cut_color_for_index(new_index)
        cut_data = {
            'num': self._next_number(self.cuts_dock.cuts_list),
            'name': name or '',
            'x1': x1, 'y1': y1, 'x2': x2, 'y2': y2,
            'bin_size': template.get('bin_size', self.cuts_dock.get_bin_size()),
            'step_size': template.get('step_size', self.cuts_dock.get_step_size()),
            'units': template.get('units', self.cuts_dock.get_units()),
            'color': color.name(),
            'fix_horizontal': template.get('fix_horizontal', False),
            'fix_vertical': template.get('fix_vertical', False),
            'fix_longitudinal': template.get('fix_longitudinal', False),
            'fix_transverse': template.get('fix_transverse', False),
            'fix_u': template.get('fix_u', False),
            'fix_v': template.get('fix_v', False),
        }
        self.cuts_dock.add_cut_to_list(self._cut_label(cut_data), cut_data)
        self.cuts_dock.set_cut_color(new_index, color)
        self._store_cut_fit(new_index, coords, fit)
        return new_index

    def _on_split_peaks_clicked(self) -> None:
        """Split the active cut into one auto-centered cut per detected peak."""
        if self.active_cut_index < 0 or len(self.cut_markers) != 2 or self.current_cut_coords is None:
            self.status_label.setText("Select or create a cut across the peaks before splitting.")
            return
        source_index = self.active_cut_index
        source_item = self.cuts_dock.cuts_list.item(source_index)
        source_data = dict(source_item.data(Qt.ItemDataRole.UserRole)) if source_item else self._current_cut_template()

        with self._busy("⏳ ACIDD is splitting peaks…"):
            x1, y1, x2, y2 = self.current_cut_coords
            bin_px, step_px = self._entered_bin_step_pixels(x1, y1, x2, y2)
            line_len = float(np.hypot(x2 - x1, y2 - y1))
            step_fit = min(max(line_len / 128.0, 0.5), max(step_px, 0.5))
            sample = self._sample_profile(x1, y1, x2, y2, bin_px, step_fit)
            if sample is None:
                self.status_label.setText("Split: could not sample the cut profile.")
                return
            t, intensities, ux, uy, line_len = sample
            peak_idx = find_profile_peaks(t, intensities, include_edges=True)
            if len(peak_idx) < 1:
                self.status_label.setText("Split: no peaks found; try Auto-center instead.")
                return

            # Isolate each peak in a window bounded by the midpoints to its neighbours,
            # then auto-center/trim within that window so neighbours don't contaminate it.
            peak_t = [float(t[i]) for i in peak_idx]
            confirm = self.app_config.confirm_split_peaks
            results = []
            for k, tc in enumerate(peak_t):
                self.status_label.setText(f"⏳ ACIDD is fitting peak {k + 1}/{len(peak_t)}…")
                QApplication.processEvents()  # repaint progress between peaks
                left = 0.0 if k == 0 else 0.5 * (peak_t[k - 1] + tc)
                right = line_len if k == len(peak_t) - 1 else 0.5 * (tc + peak_t[k + 1])
                wx1, wy1 = x1 + left * ux, y1 + left * uy
                wx2, wy2 = x1 + right * ux, y1 + right * uy
                res = self._autocenter_endpoints(wx1, wy1, wx2, wy2, bin_px, step_px)
                if res is None:
                    continue
                if confirm:
                    outcome = self._confirm_split_peak(k + 1, len(peak_t), res, bin_px, step_fit)
                    if outcome == "cancel":
                        self.status_label.setText("Split cancelled; cut unchanged.")
                        return
                    if outcome == "deny":
                        continue
                    if outcome == "accept_all":
                        confirm = False  # accept the rest of this run without asking
                    elif outcome == "always":
                        confirm = False
                        self.app_config.confirm_split_peaks = False  # persist off
                        self._schedule_session_save()
                results.append(res)
            if len(results) < 1:
                self.status_label.setText("Split: could not isolate a peak; cut unchanged.")
                return

            # Replace the source cut with one cut per isolated peak.
            self._clear_cut_markers()
            self.current_cut_coords = None
            self.active_cut_index = -1
            self.cuts_dock.cuts_list.takeItem(source_index)

            first_new = self.cuts_dock.cuts_list.count()
            # Block signals so each added cut does not fire its own selection cycle;
            # select the first new cut once, after the batch.
            lst = self.cuts_dock.cuts_list
            blocked = lst.blockSignals(True)
            try:
                for coords, fit in results:
                    self._add_fitted_cut(coords, source_data, fit)
            finally:
                lst.blockSignals(blocked)
            lst.setCurrentRow(first_new)
            self._rebuild_cut_overlays()
            self._refresh_peak_report()
            self._schedule_session_save()
            noun = "cut" if len(results) == 1 else "cuts"
            self.status_label.setText(f"Split into {len(results)} {noun}, one per peak.")

    def _confirm_split_peak(self, index: int, total: int, res, bin_px: float,
                            step_fit: float) -> str:
        """Prompt the user to accept/deny one candidate peak; return the outcome.

        Draws a transient yellow highlight over the candidate window on the main
        image and shows :class:`PeakConfirmDialog` with a preview of the trimmed
        profile. Returns ``"accept" | "deny" | "accept_all" | "always" | "cancel"``.
        """
        (nx1, ny1, nx2, ny2), fit = res
        highlight = pg.PlotCurveItem(x=[nx1, nx2], y=[ny1, ny2],
                                     pen=pg.mkPen('y', width=3))
        highlight.setZValue(10)
        self._add_plot_item(highlight)
        cx, cy = 0.5 * (nx1 + nx2), 0.5 * (ny1 + ny2)
        dot = self._create_overlay_marker(cx, cy, QColor("yellow"),
                                          filled=True, size=11.0, z_offset=6.0)

        sample = self._sample_profile(nx1, ny1, nx2, ny2, bin_px, step_fit)
        preview_x, preview_y = (sample[0], sample[1]) if sample is not None else (None, None)
        dlg = PeakConfirmDialog(index, total, preview_x, preview_y, fit,
                                x_label="Distance (px)", parent=self)
        # We're inside self._busy(): drop the wait cursor while the modal is up,
        # then restore it so the enclosing context's cleanup stays balanced.
        QApplication.restoreOverrideCursor()
        try:
            dlg.exec()
        finally:
            QApplication.setOverrideCursor(QCursor(Qt.CursorShape.WaitCursor))
            self._remove_plot_item(highlight)
            self._remove_plot_item(dot)
        return dlg.outcome

    def _update_cut_boxes_visualization(
        self,
        x1: float,
        y1: float,
        x2: float,
        y2: float,
        bin_size: float,
        step_size: float
    ) -> None:
        """Store the integration-box geometry and (re)draw the cached bin item.

        Geometry is captured here so pure view changes (pan/zoom) can re-cull and
        redraw the same cached curve item without recomputing the cut profile.
        """
        dx = x2 - x1
        dy = y2 - y1
        line_length = float(np.hypot(dx, dy))
        if line_length < 1e-6 or step_size <= 0:
            self._clear_cut_boxes()
            return

        ux = dx / line_length
        uy = dy / line_length
        # A U/V-locked cut bins across the conjugate crystal axis, so the box width
        # follows that (oblique) direction rather than pixel-perp.
        perp_dir = self._conjugate_axis_dir()
        if perp_dir is not None:
            pnorm = float(np.hypot(perp_dir[0], perp_dir[1]))
            px, py = (perp_dir[0] / pnorm, perp_dir[1] / pnorm) if pnorm > 1e-9 else (-uy, ux)
        else:
            px, py = -uy, ux

        self._cut_box_geom = {
            'x1': x1, 'y1': y1,
            'ux': ux, 'uy': uy, 'px': px, 'py': py,
            'bin_size': float(bin_size), 'step_size': float(step_size),
            'line_length': line_length,
        }
        self._redraw_cut_boxes()

    def _ensure_cut_boxes_item(self) -> pg.PlotCurveItem:
        """Lazily create the single cached curve item that draws every bin outline."""
        if self._cut_boxes_item is None:
            item = pg.PlotCurveItem(
                pen=pg.mkPen('y', width=1, style=Qt.PenStyle.DotLine),
                connect='finite',  # NaN separators break the polyline between boxes
            )
            item.setZValue(2.0)
            self._add_plot_item(item)
            self._cut_boxes_item = item
        return self._cut_boxes_item

    def _clear_cut_boxes(self) -> None:
        """Remove the cached bin item and forget its geometry."""
        if self._cut_boxes_item is not None:
            self._remove_plot_item(self._cut_boxes_item)
            self._cut_boxes_item = None
        self._cut_box_geom = None

    def _schedule_bins_redraw(self) -> None:
        """Debounce bin redraws triggered by rapid pan/zoom view changes."""
        if self._cut_box_geom is None:
            return
        if self._bins_redraw_timer is None:
            timer = QTimer(self)
            timer.setSingleShot(True)
            timer.timeout.connect(self._redraw_cut_boxes)
            self._bins_redraw_timer = timer
        self._bins_redraw_timer.start(self.BINS_REDRAW_DEBOUNCE_MS)

    def _visible_t_range(
        self, x1: float, y1: float, ux: float, uy: float, line_length: float, pad: float
    ) -> tuple[float, float] | None:
        """Clip the cut line to the padded viewport; return the visible ``t`` interval.

        Liang-Barsky parametric clip so we only build boxes that are actually on
        screen, keeping the work bounded by the FOV rather than the total bin count.
        """
        if not hasattr(self, "image_view"):
            return 0.0, line_length
        (rx0, rx1), (ry0, ry1) = self.image_view.getView().viewRange()
        rx0 -= pad; rx1 += pad; ry0 -= pad; ry1 += pad
        t0, t1 = 0.0, line_length
        for p, q in ((-ux, x1 - rx0), (ux, rx1 - x1), (-uy, y1 - ry0), (uy, ry1 - y1)):
            if abs(p) < 1e-12:
                if q < 0:
                    return None  # line parallel to this edge and fully outside it
                continue
            r = q / p
            if p < 0:
                if r > t1:
                    return None
                t0 = max(t0, r)
            else:
                if r < t0:
                    return None
                t1 = min(t1, r)
        if t0 > t1:
            return None
        return t0, t1

    def _bin_screen_length(self, ux: float, uy: float, step_size: float) -> float:
        """On-screen length (pixels) of one bin along the cut, for the zoom gate."""
        if not hasattr(self, "image_view"):
            return float('inf')
        xps, yps = self.image_view.getView().viewPixelSize()
        if xps <= 0 or yps <= 0:
            return float('inf')
        return float(np.hypot(step_size * ux / xps, step_size * uy / yps))

    def _redraw_cut_boxes(self) -> None:
        """Rebuild the cached bin item from stored geometry, culled to the FOV.

        Draws every visible bin as an outlined box when each is large enough on
        screen; when zoomed out past ``MIN_BIN_SCREEN_PX`` it falls back to a single
        swath outline (line length x bin width) so the region stays visible.
        """
        geom = self._cut_box_geom
        if geom is None or not hasattr(self, "image_view"):
            return
        item = self._ensure_cut_boxes_item()

        x1, y1 = geom['x1'], geom['y1']
        ux, uy, px, py = geom['ux'], geom['uy'], geom['px'], geom['py']
        bin_size, step_size, line_length = geom['bin_size'], geom['step_size'], geom['line_length']
        half_width = bin_size / 2.0

        def box(cx: float, cy: float, half_len: float) -> tuple[list[float], list[float]]:
            hx, hy = half_len * ux, half_len * uy
            wx, wy = half_width * px, half_width * py
            xs = [cx - hx - wx, cx + hx - wx, cx + hx + wx, cx - hx + wx, cx - hx - wx, float('nan')]
            ys = [cy - hy - wy, cy + hy - wy, cy + hy + wy, cy - hy + wy, cy - hy - wy, float('nan')]
            return xs, ys

        xs: list[float] = []
        ys: list[float] = []

        if self._bin_screen_length(ux, uy, step_size) < self.MIN_BIN_SCREEN_PX:
            # Zoomed out: one swath outline instead of an unreadable smear of bins.
            cx = x1 + (line_length / 2.0) * ux
            cy = y1 + (line_length / 2.0) * uy
            bx, by = box(cx, cy, line_length / 2.0)
            xs.extend(bx); ys.extend(by)
        else:
            trange = self._visible_t_range(x1, y1, ux, uy, line_length, pad=max(bin_size, step_size))
            if trange is not None:
                t0, t1 = trange
                first = max(0, int(np.floor(t0 / step_size)))
                last = int(np.ceil(t1 / step_size))
                half_len = step_size / 2.0
                for bin_idx in range(first, last):
                    t = (bin_idx + 0.5) * step_size
                    if t > line_length:
                        break
                    bx, by = box(x1 + t * ux, y1 + t * uy, half_len)
                    xs.extend(bx); ys.extend(by)

        item.setData(
            x=np.asarray(xs, dtype=float),
            y=np.asarray(ys, dtype=float),
            connect='finite',
        )

    def _on_marker_moved(self, marker) -> None:
        """Handle marker position changes (dragging)."""
        if self._suppress_marker_callback:
            return

        if len(self.cut_markers) != 2:
            return

        if marker is not None:
            if self.fix_horizontal or self.fix_vertical:
                self._apply_axis_constraints(marker)
            elif self._directional_lock_active():
                # Endpoint drags may only change length (symmetric about the fixed
                # centre); rotating one end freely would break the L/T/U/V lock.
                self._apply_lt_resize(marker)
            # The drag gesture ends on button release (dragging cleared first).
            if not getattr(marker, "dragging", True):
                self._lt_resize_pivot = None
        elif self._directional_lock_active():
            # Whole-cut moves (line drag, nudge, auto-center, HKL entry) shift the
            # centre, so re-derive the locked direction there and rotate about it.
            self._reorient_lt_about_center()

        x1, y1 = self.cut_markers[0].get_data_pos()
        x2, y2 = self.cut_markers[1].get_data_pos()

        if self.cut_line is not None:
            self.cut_line.setData([x1, x2], [y1, y2])

        self.current_cut_coords = (x1, y1, x2, y2)
        self._compute_and_display_cut()
        self._update_active_cut_data(x1, y1, x2, y2)
        self._update_endpoint_fields()
        self._rebuild_cut_overlays()
        self._style_active_cut_line()
        self._apply_active_marker_styles()

    def _translate_active_cut(self, dx: float, dy: float) -> None:
        if len(self.cut_markers) != 2 or (dx == 0 and dy == 0):
            return

        prev_suppress = self._suppress_marker_callback
        self._suppress_marker_callback = True
        try:
            for marker in self.cut_markers:
                x, y = marker.get_data_pos()
                marker.set_data_pos(x + dx, y + dy)
        finally:
            self._suppress_marker_callback = prev_suppress

        self._on_marker_moved(None)

    def _on_cut_line_dragged(self, dx: float, dy: float) -> None:
        """Translate both markers when the cut line is dragged."""
        self._translate_active_cut(dx, dy)

    def _nudge_active_cut(self, dx: float, dy: float) -> None:
        if self.active_cut_index < 0:
            return
        self._translate_active_cut(dx, dy)

    def _apply_axis_constraints(self, moving_marker: DraggableMarker) -> None:
        """Force only the dragged marker to respect horizontal/vertical locks."""
        if len(self.cut_markers) != 2 or not (self.fix_horizontal or self.fix_vertical):
            return

        if moving_marker not in self.cut_markers:
            return

        anchor_marker = self.cut_markers[1] if moving_marker is self.cut_markers[0] else self.cut_markers[0]
        anchor_x, anchor_y = anchor_marker.get_data_pos()
        move_x, move_y = moving_marker.get_data_pos()

        if self.fix_vertical:
            move_x = anchor_x
        if self.fix_horizontal:
            move_y = anchor_y

        prev_suppress = self._suppress_marker_callback
        self._suppress_marker_callback = True
        try:
            moving_marker.set_data_pos(move_x, move_y)
        finally:
            self._suppress_marker_callback = prev_suppress

    def _directional_lock_active(self) -> bool:
        """True when a rotation-style lock (L/T or U/V) is active on the cut."""
        return bool(
            self.fix_longitudinal or self.fix_transverse or self.fix_u or self.fix_v
        )

    def _uv_axis_dirs(self):
        """``(u_dir, v_dir)`` unit pixel vectors for the crystal axes, or ``None``."""
        geom = self.vm.get_slice_geometry()
        if geom is None:
            return None
        axes = geom.inplane_axis_dirs()
        if axes is None:
            return None
        u_dir, v_dir, _, _ = axes
        return (float(u_dir[0]), float(u_dir[1])), (float(v_dir[0]), float(v_dir[1]))

    def _conjugate_axis_dir(self) -> tuple[float, float] | None:
        """Unit width direction for a U/V-locked cut (the *other* crystal axis).

        A U-locked cut runs along U and bins across V, and vice-versa, so the
        integration box width follows the conjugate axis. Returns ``None`` when no
        U/V lock is active or the geometry is unavailable.
        """
        if not (self.fix_u or self.fix_v):
            return None
        dirs = self._uv_axis_dirs()
        if dirs is None:
            return None
        u_dir, v_dir = dirs
        return v_dir if self.fix_u else u_dir

    def _lt_unit_direction(
        self,
        cx: float,
        cy: float,
        fix_long: bool | None = None,
        fix_trans: bool | None = None,
        fix_u: bool | None = None,
        fix_v: bool | None = None,
    ) -> tuple[float, float] | None:
        """Unit locked direction at pixel ``(cx, cy)`` for the active L/T or U/V lock.

        For L/T, returns the radial (L) or perpendicular (T) unit vector, or ``None``
        when the point sits within :attr:`LT_ORIGIN_GUARD_PX` of the in-plane
        reciprocal origin (where the direction is undefined and flips wildly).  For
        U/V, returns the crystal-axis unit vector (constant across the slice, so no
        origin guard).  Returns ``None`` when no such lock is active or no HKL
        geometry exists.
        """
        if fix_long is None:
            fix_long = self.fix_longitudinal
        if fix_trans is None:
            fix_trans = self.fix_transverse
        if fix_u is None:
            fix_u = self.fix_u
        if fix_v is None:
            fix_v = self.fix_v

        if fix_u or fix_v:
            dirs = self._uv_axis_dirs()
            if dirs is None:
                return None
            u_dir, v_dir = dirs
            direction = u_dir if fix_u else v_dir
        elif fix_long or fix_trans:
            geom = self.vm.get_slice_geometry()
            if geom is None:
                return None
            if geom.inplane_radial_norm(cx, cy) * geom.scale < self.LT_ORIGIN_GUARD_PX:
                return None
            l_dir, t_dir, _ = geom.radial_transverse(cx, cy)
            direction = l_dir if fix_long else t_dir
        else:
            return None

        norm = float(np.hypot(float(direction[0]), float(direction[1])))
        if norm < 1e-9:
            return None
        return float(direction[0]) / norm, float(direction[1]) / norm

    def _lt_reorient_coords(
        self,
        coords: tuple[float, float, float, float],
        fix_long: bool | None = None,
        fix_trans: bool | None = None,
        fix_u: bool | None = None,
        fix_v: bool | None = None,
    ) -> tuple[float, float, float, float]:
        """Rotate a cut about its own centre onto the locked (L/T or U/V) direction.

        Length is preserved and the endpoint order (which end is 'start') is kept.
        Returns ``coords`` unchanged when no such lock is active/defined at the
        centre.
        """
        x1, y1, x2, y2 = coords
        cx, cy = (x1 + x2) / 2.0, (y1 + y2) / 2.0
        length = float(np.hypot(x2 - x1, y2 - y1))
        if length < 1e-6:
            return coords
        direction = self._lt_unit_direction(cx, cy, fix_long, fix_trans, fix_u, fix_v)
        if direction is None:
            return coords
        ux, uy = direction
        # Keep endpoint 2 on the side it currently sits, so the cut doesn't flip.
        if (x2 - x1) * ux + (y2 - y1) * uy < 0.0:
            ux, uy = -ux, -uy
        half = length / 2.0
        return (cx - half * ux, cy - half * uy, cx + half * ux, cy + half * uy)

    def _reorient_lt_about_center(self) -> None:
        """Rotate the active cut about its centre onto the current L/T direction."""
        if len(self.cut_markers) != 2:
            return
        x1, y1 = self.cut_markers[0].get_data_pos()
        x2, y2 = self.cut_markers[1].get_data_pos()
        nx1, ny1, nx2, ny2 = self._lt_reorient_coords((x1, y1, x2, y2))
        if (nx1, ny1, nx2, ny2) == (x1, y1, x2, y2):
            return
        prev_suppress = self._suppress_marker_callback
        self._suppress_marker_callback = True
        try:
            self.cut_markers[0].set_data_pos(nx1, ny1)
            self.cut_markers[1].set_data_pos(nx2, ny2)
        finally:
            self._suppress_marker_callback = prev_suppress

    def _on_marker_drag_start(self, marker: DraggableMarker) -> None:
        """Capture the fixed centre pivot when an L/T or U/V endpoint drag begins."""
        if len(self.cut_markers) == 2 and self._directional_lock_active():
            x1, y1 = self.cut_markers[0].get_data_pos()
            x2, y2 = self.cut_markers[1].get_data_pos()
            self._lt_resize_pivot = ((x1 + x2) / 2.0, (y1 + y2) / 2.0)
        else:
            self._lt_resize_pivot = None

    def _apply_lt_resize(self, moving_marker: DraggableMarker) -> None:
        """Resize an L/T-locked cut by dragging one end, symmetric about its centre.

        The centre pivot (captured at drag start) is held fixed so the L/T direction
        there stays valid; the dragged end is projected onto the L/T axis and the
        opposite end is mirrored across the centre. Only the length changes.
        """
        if len(self.cut_markers) != 2 or not self._directional_lock_active():
            return
        if moving_marker not in self.cut_markers:
            return

        if self._lt_resize_pivot is not None:
            cx, cy = self._lt_resize_pivot
        else:
            x1, y1 = self.cut_markers[0].get_data_pos()
            x2, y2 = self.cut_markers[1].get_data_pos()
            cx, cy = (x1 + x2) / 2.0, (y1 + y2) / 2.0

        mx, my = moving_marker.get_data_pos()
        direction = self._lt_unit_direction(cx, cy)
        if direction is None:
            # L/T undefined at the centre (e.g. on the reciprocal origin): keep the
            # current axis and still resize symmetrically about the pivot.
            vx, vy = mx - cx, my - cy
            n = float(np.hypot(vx, vy))
            if n < 1e-6:
                return
            ux, uy = vx / n, vy / n
        else:
            ux, uy = direction

        # Signed half-length = projection of the dragged end onto the L/T axis.
        proj = (mx - cx) * ux + (my - cy) * uy
        if abs(proj) < 1e-6:
            return
        other = self.cut_markers[1] if moving_marker is self.cut_markers[0] else self.cut_markers[0]

        prev_suppress = self._suppress_marker_callback
        self._suppress_marker_callback = True
        try:
            moving_marker.set_data_pos(cx + proj * ux, cy + proj * uy)
            other.set_data_pos(cx - proj * ux, cy - proj * uy)
        finally:
            self._suppress_marker_callback = prev_suppress

    def _enforce_orientation(self) -> None:
        if len(self.cut_markers) != 2:
            return
        if self.fix_horizontal or self.fix_vertical:
            # Use the end marker as the moving point so the start point stays the anchor.
            self._apply_axis_constraints(self.cut_markers[1])
        elif self._directional_lock_active():
            # Snap onto the locked (L/T or U/V) direction at the cut's current
            # centre, keeping length.
            self._reorient_lt_about_center()

    def _persist_active_cut_constraints(self) -> None:
        if self.active_cut_index < 0:
            return
        current_item = self.cuts_dock.cuts_list.currentItem()
        if current_item is None:
            return
        cut_data = current_item.data(Qt.ItemDataRole.UserRole) or {}
        cut_data['fix_horizontal'] = self.fix_horizontal
        cut_data['fix_vertical'] = self.fix_vertical
        cut_data['fix_longitudinal'] = self.fix_longitudinal
        cut_data['fix_transverse'] = self.fix_transverse
        cut_data['fix_u'] = self.fix_u
        cut_data['fix_v'] = self.fix_v
        current_item.setData(Qt.ItemDataRole.UserRole, cut_data)
        self._schedule_session_save()

    def _reset_constraint_state(self) -> None:
        self.fix_horizontal = False
        self.fix_vertical = False
        self.fix_longitudinal = False
        self.fix_transverse = False
        self.fix_u = False
        self.fix_v = False
        self.cuts_dock.set_orientation_checked(None)

    def _apply_cut_constraint_state(self, cut_data: dict[str, Any]) -> None:
        active = None
        for name in ("horizontal", "vertical", "longitudinal", "transverse", "u", "v"):
            if bool(cut_data.get(f"fix_{name}", False)):
                active = name
                break
        self.fix_horizontal = active == "horizontal"
        self.fix_vertical = active == "vertical"
        self.fix_longitudinal = active == "longitudinal"
        self.fix_transverse = active == "transverse"
        self.fix_u = active == "u"
        self.fix_v = active == "v"
        self.cuts_dock.set_orientation_checked(active)
    
    def _clear_cut_markers(self) -> None:
        """Remove all cut markers and lines from the plot."""
        for marker in self.cut_markers:
            marker.cleanup()
            self._remove_marker_graphic(marker)
        self.cut_markers.clear()
        self._remove_preview_line()
        self._set_crosshair_visible(False)
        
        if self.cut_line is not None:
            self._remove_plot_item(self.cut_line)
            self.cut_line = None

        # Clear integration boxes and the center marker
        self._clear_cut_boxes()
        self._remove_active_center_marker()

    def _clear_cut_overlays(self) -> None:
        if not hasattr(self, "image_view"):
            return
        for overlay in self.cut_overlays:
            line = overlay.get("line")
            label = overlay.get("label")
            start_marker = overlay.get("start_marker")
            end_marker = overlay.get("end_marker")
            if line is not None:
                self._remove_plot_item(line)
            if label is not None:
                self._remove_plot_item(label)
            if start_marker is not None:
                self._remove_plot_item(start_marker)
            if end_marker is not None:
                self._remove_plot_item(end_marker)
        self.cut_overlays.clear()

    def _rebuild_cut_overlays(self) -> None:
        if not hasattr(self, "image_view"):
            return
        self._clear_cut_overlays()
        inactive_op = self._inactive_overlay_opacity()
        cut_count = self.cuts_dock.cuts_list.count()
        for idx in range(cut_count):
            item = self.cuts_dock.cuts_list.item(idx)
            if item is None:
                continue
            cut_data = item.data(Qt.ItemDataRole.UserRole) or {}
            x1 = cut_data.get('x1')
            y1 = cut_data.get('y1')
            x2 = cut_data.get('x2')
            y2 = cut_data.get('y2')
            if None in (x1, y1, x2, y2):
                continue
            assert x1 is not None and y1 is not None and x2 is not None and y2 is not None
            x1f = float(x1)
            y1f = float(y1)
            x2f = float(x2)
            y2f = float(y2)

            is_active = idx == self.active_cut_index
            color = self._cut_color_from_data(cut_data, idx)
            self.cuts_dock.set_cut_color(idx, color)

            overlay_line: SelectableCutOverlayLine | None = None
            start_marker = None
            end_marker = None

            if not is_active:
                pen = pg.mkPen(color, width=2.2)
                overlay_line = SelectableCutOverlayLine(
                    idx,
                    self._on_cut_overlay_clicked,
                    pen=pen,
                    x=[x1f, x2f],
                    y=[y1f, y2f],
                )
                overlay_line.setZValue(1.5)
                overlay_line.setOpacity(inactive_op)
                self._add_plot_item(overlay_line)

                start_marker = self._create_overlay_marker(x1f, y1f, color, filled=True, size=7.5)
                end_marker = self._create_overlay_marker(x2f, y2f, color, filled=False, size=7.5)
                # Uniform fade: override the marker's self-set opacity so line + both
                # markers + label all recede by the same amount.
                start_marker.setOpacity(inactive_op)
                end_marker.setOpacity(inactive_op)

            num = cut_data.get('num')
            disp_num = num if num is not None else idx + 1
            cut_name = str(cut_data.get('name') or '').strip()
            overlay_text = f"{disp_num}: {cut_name}" if cut_name else str(disp_num)
            label = pg.TextItem(text=overlay_text, color=color)
            mid_x = (x1f + x2f) / 2.0
            mid_y = (y1f + y2f) / 2.0
            label.setPos(mid_x + 4, mid_y + 4)
            label.setZValue((overlay_line.zValue() + 1) if overlay_line is not None else 3.0)
            label.setOpacity(0.95 if is_active else inactive_op)
            self._bind_overlay_click(label, idx)
            self._add_plot_item(label)

            self.cut_overlays.append(
                {
                    'line': overlay_line,
                    'label': label,
                    'start_marker': start_marker,
                    'end_marker': end_marker,
                }
            )

            if start_marker is not None:
                self._bind_overlay_click(start_marker, idx)
            if end_marker is not None:
                self._bind_overlay_click(end_marker, idx)

    def _clear_active_cut_selection(self) -> None:
        """Clear the current cut selection and associated visuals."""
        self.cuts_dock.cuts_list.clearSelection()
        self.cuts_dock.cuts_list.setCurrentRow(-1)
        self._clear_cut_markers()
        self.current_cut_coords = None
        self.active_cut_index = -1
        self.cut_profile_dock.clear_plot()
        self._reset_constraint_state()
        self._rebuild_cut_overlays()
        self._update_view_mouse_mode()
    
    def _on_delete_cut_clicked(self) -> None:
        """Handle deletion of the selected cut."""
        cut_data = self.cuts_dock.get_current_cut_data()
        if cut_data is None:
            return
        
        # Remove from list. Block signals so takeItem's auto-select of a neighbor
        # does not fire a full selection cycle (compute_cut + fit + overlay rebuild)
        # that we immediately discard below by clearing markers + blanking the plot.
        lst = self.cuts_dock.cuts_list
        blocked = lst.blockSignals(True)
        self.cuts_dock.remove_current_cut()
        lst.blockSignals(blocked)
        self.active_cut_index = -1  # nothing active after a delete
        
        # Clear markers and plot if this was the active cut
        self._clear_cut_markers()
        self.current_cut_coords = None
        self.cut_profile_dock.update_cut_plot(np.array([]), np.array([]))
        if self.cuts_dock.cuts_list.count() == 0:
            self._reset_constraint_state()
        
        self.status_label.setText("Cut deleted")
        self._rebuild_cut_overlays()
        if self.cuts_dock.cuts_list.count() == 0:
            self.active_cut_index = -1
        self._update_view_mouse_mode()
        self._refresh_peak_report()
        self._schedule_session_save()

    def _on_delete_all_cuts_clicked(self) -> None:
        """Delete every cut after user confirmation."""
        count = self.cuts_dock.cuts_list.count()
        if count == 0:
            return
        reply = QMessageBox.question(
            self,
            "Delete All Cuts",
            f"Delete all {count} cut(s)? This cannot be undone.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        lst = self.cuts_dock.cuts_list
        blocked = lst.blockSignals(True)
        self.cuts_dock.clear_cuts_list()
        lst.blockSignals(blocked)
        self.active_cut_index = -1

        self._clear_cut_markers()
        self.current_cut_coords = None
        self.cut_profile_dock.update_cut_plot(np.array([]), np.array([]))
        self._reset_constraint_state()

        self.status_label.setText(f"Deleted all {count} cut(s)")
        self._rebuild_cut_overlays()
        self._update_view_mouse_mode()
        self._refresh_peak_report()
        self._schedule_session_save()

    def _on_bin_size_changed(self, value: float) -> None:
        """Handle bin size change."""
        if self.current_cut_coords is not None:
            self._compute_and_display_cut()
            self._update_active_cut_params(bin_size=value)

    def _on_step_size_changed(self, value: float) -> None:
        """Handle step size change."""
        if self.current_cut_coords is not None:
            self._compute_and_display_cut()
            self._update_active_cut_params(step_size=value)
    
    def _on_cut_selected(self, index: int) -> None:
        """Handle selection of a cut from the list."""
        cut_data = self.cuts_dock.get_current_cut_data()
        if cut_data is None:
            return
        self.active_cut_index = index
        self._apply_cut_constraint_state(cut_data)

        # Restore this cut's unit mode + bin/step values into the dock.
        units = cut_data.get('units', 'pixels')
        if units == 'hkl' and not self.vm.has_hkl():
            units = 'pixels'
        self.cuts_dock.set_units(
            units,
            cut_data.get('bin_size', self.cuts_dock.get_bin_size()),
            cut_data.get('step_size', self.cuts_dock.get_step_size()),
        )
        self.cuts_dock.set_endpoints_enabled(self.vm.has_hkl())

        # Clear existing markers
        self._clear_cut_markers()
        
        # Restore cut coordinates
        x1 = cut_data['x1']
        y1 = cut_data['y1']
        x2 = cut_data['x2']
        y2 = cut_data['y2']
        
        # Recreate draggable markers
        self._create_marker(x1, y1, "start")
        self._create_marker(x2, y2, "end")
        
        # Recreate line
        pen = pg.mkPen('r', width=2, style=Qt.PenStyle.DashLine)
        self.cut_line = DraggableCutLine(
            self.image_view.getView(),
            on_dragged=self._on_cut_line_dragged,
            on_clicked=self._on_active_cut_line_clicked,
            pen=pen,
        )
        self.cut_line.setData([x1, x2], [y1, y2])
        self._add_plot_item(self.cut_line)
        self._style_active_cut_line()
        self._apply_active_marker_styles()
        
        # Store coordinates and recompute
        self.current_cut_coords = (x1, y1, x2, y2)
        self._compute_and_display_cut()
        # If this cut was already fitted, redraw its fit overlay on the profile so
        # the fit persists across selections (not just at the moment it was made).
        stored_fit = cut_data.get('fit')
        if isinstance(stored_fit, dict):
            self._display_active_cut_fit(note_estimate=(stored_fit.get('method') == 'estimate'))
        self._update_endpoint_fields()
        self._rebuild_cut_overlays()
        self._update_view_mouse_mode()
    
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
