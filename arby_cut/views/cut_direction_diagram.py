"""A tiny painted diagram clarifying the two cut-size directions.

The Cuts dock (and the Settings dialog) show this next to the two size spinboxes so
it is obvious that one control is the box **width perpendicular** to the cut line and
the other is the **step along** the cut line.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, QPointF
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap, QPolygonF, QFont
from PySide6.QtWidgets import QLabel


def _arrow_head(painter: QPainter, tip: QPointF, dx: float, dy: float, size: float = 5.0) -> None:
    """Draw a small filled triangle at ``tip`` pointing in direction (dx, dy)."""
    length = (dx * dx + dy * dy) ** 0.5 or 1.0
    ux, uy = dx / length, dy / length          # unit direction
    px, py = -uy, ux                            # perpendicular
    base = QPointF(tip.x() - ux * size, tip.y() - uy * size)
    left = QPointF(base.x() + px * size * 0.6, base.y() + py * size * 0.6)
    right = QPointF(base.x() - px * size * 0.6, base.y() - py * size * 0.6)
    painter.drawPolygon(QPolygonF([tip, left, right]))


def make_cut_direction_diagram() -> QLabel:
    """Return a QLabel holding a ~110x84 diagram of the cut with labelled arrows."""
    w, h = 110, 84
    pm = QPixmap(w, h)
    pm.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pm)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    font = QFont()
    font.setPointSize(7)
    painter.setFont(font)

    # The cut line (diagonal), drawn in a muted colour.
    line_color = QColor(150, 150, 150)
    p1 = QPointF(20, 64)
    p2 = QPointF(90, 20)
    painter.setPen(QPen(line_color, 2))
    painter.drawLine(p1, p2)

    # Direction unit vectors: along the cut and perpendicular to it.
    dx, dy = p2.x() - p1.x(), p2.y() - p1.y()
    length = (dx * dx + dy * dy) ** 0.5 or 1.0
    ax, ay = dx / length, dy / length          # along
    nx, ny = -ay, ax                            # perpendicular

    mid = QPointF((p1.x() + p2.x()) / 2, (p1.y() + p2.y()) / 2)

    # Step arrow: ALONG the cut (green), drawn as a short double-headed segment.
    green = QColor(60, 170, 90)
    painter.setPen(QPen(green, 1.6))
    painter.setBrush(green)
    s0 = QPointF(mid.x() - ax * 16, mid.y() - ay * 16)
    s1 = QPointF(mid.x() + ax * 16, mid.y() + ay * 16)
    painter.drawLine(s0, s1)
    _arrow_head(painter, s1, ax, ay)
    _arrow_head(painter, s0, -ax, -ay)
    painter.drawText(4, 14, "step ∥")

    # Width arrow: PERPENDICULAR to the cut (orange), across the line.
    orange = QColor(210, 130, 40)
    painter.setPen(QPen(orange, 1.6))
    painter.setBrush(orange)
    wtail = QPointF(mid.x() - nx * 13, mid.y() - ny * 13)
    whead = QPointF(mid.x() + nx * 13, mid.y() + ny * 13)
    painter.drawLine(wtail, whead)
    _arrow_head(painter, whead, nx, ny)
    _arrow_head(painter, wtail, -nx, -ny)
    painter.drawText(60, 80, "width ⊥")

    painter.end()

    label = QLabel()
    label.setPixmap(pm)
    label.setToolTip(
        "Step ∥ : spacing between integration boxes ALONG the cut line.\n"
        "Width ⊥ : integration-box width PERPENDICULAR to the cut line."
    )
    return label
