from __future__ import annotations

from PySide6.QtWidgets import QDockWidget, QWidget, QVBoxLayout
from PySide6.QtCore import Qt
import pyqtgraph as pg


class CutProfileDock(QDockWidget):
    """Dock widget dedicated to displaying the integrated intensity profile."""

    def __init__(self, parent=None):
        super().__init__("Cut Profile", parent)
        self.setObjectName("CutProfileDock")
        self.setAllowedAreas(
            Qt.DockWidgetArea.BottomDockWidgetArea
            | Qt.DockWidgetArea.TopDockWidgetArea
        )
        self.setFeatures(
            QDockWidget.DockWidgetFeature.DockWidgetMovable
            | QDockWidget.DockWidgetFeature.DockWidgetFloatable
            | QDockWidget.DockWidgetFeature.DockWidgetClosable
        )

        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(2, 2, 2, 2)
        layout.setSpacing(2)

        self.cut_plot = pg.PlotWidget(title="Integrated Intensity")
        self.cut_plot.setLabel('left', 'Intensity')
        self.cut_plot.setLabel('bottom', 'Bin Number')
        # r.l.u. x-values are small; disable pyqtgraph's auto SI prefix so the
        # axis shows plain numbers (e.g. 0.02) instead of a "x0.001" multiplier.
        self.cut_plot.getAxis('bottom').enableAutoSIPrefix(False)
        self.cut_plot.showGrid(x=True, y=True, alpha=0.3)
        self.cut_plot.setMinimumHeight(160)
        layout.addWidget(self.cut_plot)
        self.setWidget(container)

    def update_cut_plot(self, x_values, intensities, x_label="Bin Number", title="Integrated Intensity",
                        fit_x=None, fit_y=None):
        self.cut_plot.clear()
        self.cut_plot.setLabel('bottom', x_label)
        self.cut_plot.setTitle(title)
        if (
            x_values is None
            or intensities is None
            or len(x_values) == 0
        ):
            return
        self.cut_plot.plot(x_values, intensities, pen='r', symbol='o', symbolSize=5)
        # Optional fitted-curve overlay (e.g. from the auto-centerer).
        if fit_x is not None and fit_y is not None and len(fit_x) > 0:
            self.cut_plot.plot(fit_x, fit_y, pen=pg.mkPen('c', width=2))

    def clear_plot(self):
        self.cut_plot.clear()
