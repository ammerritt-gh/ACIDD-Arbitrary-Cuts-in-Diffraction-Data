from __future__ import annotations

from PySide6.QtWidgets import (
    QDockWidget,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QAbstractItemView,
    QHeaderView,
    QMenu,
)
from PySide6.QtCore import Qt, Signal


class PeakReportDock(QDockWidget):
    """Dock showing one row per cut with its fitted peak center and intensity.

    Rows are supplied by the main window (already formatted as strings) via
    :meth:`update_rows`; the dock owns only the table and the CSV-export button.
    """

    export_csv_clicked = Signal()
    rename_requested = Signal(int)  # table row the user asked to rename

    # Full catalog of displayable columns in canonical order: (display header, row-dict key).
    # The visible subset is chosen via ``set_visible_columns``; the row dicts built by the
    # main window already carry every key, so any subset can be shown without recomputation.
    ALL_COLUMNS = [
        ("#", "num"),
        ("Cut", "name"),
        ("Center (H, K, L) / px", "center"),
        ("Direction", "direction"),
        ("Integrated", "integrated"),
        ("Radius", "radius"),
        ("Raw", "raw"),
        ("Background", "background"),
        ("Height", "height"),
        ("FWHM", "fwhm"),
        ("Eta", "eta"),
    ]

    # Active (visible) columns; defaults to the slim key set. Replaced by set_visible_columns.
    DEFAULT_COLUMN_KEYS = ["num", "name", "center", "direction", "integrated"]

    def __init__(self, parent=None):
        super().__init__("Peak Report", parent)
        self.setObjectName("PeakReportDock")
        self.setAllowedAreas(Qt.DockWidgetArea.AllDockWidgetAreas)
        self.setFeatures(
            QDockWidget.DockWidgetFeature.DockWidgetMovable
            | QDockWidget.DockWidgetFeature.DockWidgetFloatable
            | QDockWidget.DockWidgetFeature.DockWidgetClosable
        )

        # Active columns (subset of ALL_COLUMNS), keyed off the default key set.
        self.COLUMNS = self._columns_for_keys(self.DEFAULT_COLUMN_KEYS)

        container = QWidget()
        layout = QVBoxLayout(container)

        self.table = QTableWidget(0, len(self.COLUMNS))
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.verticalHeader().setVisible(False)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._on_table_context_menu)
        self._apply_header_config()
        layout.addWidget(self.table)

        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        self.export_btn = QPushButton("Export CSV…")
        self.export_btn.setToolTip("Write the peak report to a CSV file")
        self.export_btn.setAutoDefault(False)
        self.export_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.export_btn.clicked.connect(self.export_csv_clicked.emit)
        btn_layout.addWidget(self.export_btn)
        layout.addLayout(btn_layout)

        self.setWidget(container)

    def _on_table_context_menu(self, pos) -> None:
        """Right-click menu on a report row: request a rename for that row."""
        item = self.table.itemAt(pos)
        if item is None:
            return
        row = item.row()
        menu = QMenu(self.table)
        rename_action = menu.addAction("Rename…")
        chosen = menu.exec(self.table.viewport().mapToGlobal(pos))
        if chosen is rename_action:
            self.rename_requested.emit(row)

    def selected_rows(self) -> list[int]:
        """Indices of the currently selected report rows, ascending."""
        return sorted({idx.row() for idx in self.table.selectionModel().selectedRows()})

    def _columns_for_keys(self, keys) -> list[tuple[str, str]]:
        """Return (header, key) tuples from ALL_COLUMNS in canonical order.

        Unknown keys are ignored; ``num`` and ``name`` are always kept so the table
        never renders without an identifier column.
        """
        wanted = set(keys) | {"num", "name"}
        return [(h, k) for (h, k) in self.ALL_COLUMNS if k in wanted]

    def _apply_header_config(self) -> None:
        """Set column count/labels and the resize behavior for the current COLUMNS."""
        self.table.setColumnCount(len(self.COLUMNS))
        self.table.setHorizontalHeaderLabels([h for h, _ in self.COLUMNS])
        header = self.table.horizontalHeader()
        # Columns size to their content and stay user-draggable; the last column
        # absorbs surplus width. A horizontal scrollbar appears when the dock is
        # narrower than the content instead of crushing every column.
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setStretchLastSection(True)

    def set_visible_columns(self, keys) -> None:
        """Rebuild the table to show only ``keys`` (canonical order, unknown ignored).

        The caller re-populates rows afterwards (via the main window's refresh).
        """
        self.COLUMNS = self._columns_for_keys(keys)
        self.table.setRowCount(0)
        self._apply_header_config()

    def update_rows(self, rows: list[dict]) -> None:
        """Replace the table contents with ``rows`` (list of display-string dicts)."""
        self.table.setRowCount(len(rows))
        for r, row in enumerate(rows):
            for c, (_, key) in enumerate(self.COLUMNS):
                item = QTableWidgetItem(str(row.get(key, "")))
                if key in ("integrated", "num"):
                    item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.table.setItem(r, c, item)
        self.table.resizeColumnsToContents()
        self.export_btn.setEnabled(any(row.get("center", "—") != "—" for row in rows))
