"""Accept/deny dialog shown per candidate peak during Split Peaks.

A pure prompt: it shows the candidate's 1-D profile slice with the fitted curve
and center marker, and returns which action the user chose via :attr:`outcome`.
It does not touch app state -- the caller acts on the outcome.
"""

from __future__ import annotations

import numpy as np
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
)
import pyqtgraph as pg


class PeakConfirmDialog(QDialog):
    """Modal accept/deny prompt for one candidate peak.

    ``outcome`` is one of ``"accept" | "deny" | "accept_all" | "always" |
    "cancel"`` after ``exec()`` (``"cancel"`` also when the window is closed).
    """

    def __init__(self, index: int, total: int, x_values, intensities, fit,
                 x_label: str = "Distance", parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Split Peaks — Confirm Peak")
        self.setModal(True)
        self.outcome = "cancel"

        layout = QVBoxLayout(self)

        header = QLabel(f"Peak {index} of {total}")
        header.setStyleSheet("font-weight: bold;")
        layout.addWidget(header)

        if fit is not None and getattr(fit, "ok", False):
            layout.addWidget(QLabel(
                f"center {fit.center:.3g}    FWHM {fit.fwhm:.3g}    "
                f"height {fit.height:.3g}"))

        # --- Candidate profile plot --------------------------------------------
        plot = pg.PlotWidget(title="Candidate peak")
        plot.setLabel('left', 'Intensity')
        plot.setLabel('bottom', x_label)
        plot.getAxis('bottom').enableAutoSIPrefix(False)
        plot.showGrid(x=True, y=True, alpha=0.3)
        plot.setMinimumSize(360, 200)
        if x_values is not None and intensities is not None and len(x_values) > 0:
            plot.plot(x_values, intensities, pen='r', symbol='o', symbolSize=5)
            if fit is not None and getattr(fit, "ok", False) and len(x_values) >= 2:
                xd = np.linspace(float(np.min(x_values)), float(np.max(x_values)), 240)
                plot.plot(xd, fit.curve(xd), pen=pg.mkPen('c', width=2))
                plot.addItem(pg.InfiniteLine(pos=float(fit.center), angle=90,
                                             pen=pg.mkPen('y', width=1.5)))
        layout.addWidget(plot)

        # --- Action buttons -----------------------------------------------------
        buttons = QHBoxLayout()
        for label, action, default in (
            ("Accept", "accept", True),
            ("Deny", "deny", False),
            ("Accept all now", "accept_all", False),
            ("Always accept", "always", False),
            ("Cancel", "cancel", False),
        ):
            btn = QPushButton(label)
            btn.setAutoDefault(default)
            btn.setDefault(default)
            btn.clicked.connect(lambda _=False, a=action: self._choose(a))
            buttons.addWidget(btn)
        layout.addLayout(buttons)

        caption = QLabel("“Always accept” can be re-enabled later in Preferences.")
        caption.setStyleSheet("color: gray; font-size: 11px;")
        layout.addWidget(caption)

    def _choose(self, action: str) -> None:
        self.outcome = action
        if action == "cancel":
            self.reject()
        else:
            self.accept()
