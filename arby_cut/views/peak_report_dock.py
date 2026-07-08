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
)
from PySide6.QtCore import Qt, Signal


class PeakReportDock(QDockWidget):
    """Dock showing one row per cut with its fitted peak center and intensity.

    Rows are supplied by the main window (already formatted as strings) via
    :meth:`update_rows`; the dock owns only the table and the CSV-export button.
    """

    export_csv_clicked = Signal()

    # (display header, row-dict key)
    COLUMNS = [
        ("#", "num"),
        ("Cut", "name"),
        ("Center (H, K, L) / px", "center"),
        ("Integrated", "integrated"),
    ]

    def __init__(self, parent=None):
        super().__init__("Peak Report", parent)
        self.setObjectName("PeakReportDock")
        self.setAllowedAreas(Qt.DockWidgetArea.AllDockWidgetAreas)
        self.setFeatures(
            QDockWidget.DockWidgetFeature.DockWidgetMovable
            | QDockWidget.DockWidgetFeature.DockWidgetFloatable
            | QDockWidget.DockWidgetFeature.DockWidgetClosable
        )

        container = QWidget()
        layout = QVBoxLayout(container)

        self.table = QTableWidget(0, len(self.COLUMNS))
        self.table.setHorizontalHeaderLabels([h for h, _ in self.COLUMNS])
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.verticalHeader().setVisible(False)
        header = self.table.horizontalHeader()
        # Columns size to their content and stay user-draggable; the last column
        # (Integrated) absorbs surplus width. A horizontal scrollbar appears when
        # the dock is narrower than the content instead of crushing every column.
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setStretchLastSection(True)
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
