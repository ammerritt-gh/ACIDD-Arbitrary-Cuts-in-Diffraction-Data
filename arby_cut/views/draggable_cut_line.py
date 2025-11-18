from __future__ import annotations

import pyqtgraph as pg
from PySide6.QtCore import Qt
from PySide6.QtGui import QCursor


class DraggableCutLine(pg.PlotCurveItem):
    """Plot curve item that supports dragging to translate a cut."""

    def __init__(self, view, on_dragged=None, **kwargs):
        super().__init__(**kwargs)
        self.view = view
        self.on_dragged = on_dragged
        self._drag_active = False
        self._enabled = True
        self.setZValue(90)
        self.setAcceptedMouseButtons(Qt.MouseButton.LeftButton)
        self.setCursor(QCursor(Qt.CursorShape.OpenHandCursor))

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = enabled

    def mousePressEvent(self, event):
        if not self._enabled or event.button() != Qt.MouseButton.LeftButton:
            event.ignore()
            return
        self._drag_active = True
        self.setCursor(QCursor(Qt.CursorShape.ClosedHandCursor))
        event.accept()

    def mouseReleaseEvent(self, event):
        if self._drag_active and event.button() == Qt.MouseButton.LeftButton:
            self._drag_active = False
            self.setCursor(QCursor(Qt.CursorShape.OpenHandCursor))
            event.accept()
            return
        event.ignore()

    def mouseDragEvent(self, event):
        if not self._drag_active or not self._enabled or self.view is None:
            event.ignore()
            return

        last_scene = event.lastScenePos()
        current_scene = event.scenePos()
        if last_scene is None or current_scene is None:
            event.ignore()
            return

        last_point = self.view.mapSceneToView(last_scene)
        current_point = self.view.mapSceneToView(current_scene)
        dx = float(current_point.x() - last_point.x())
        dy = float(current_point.y() - last_point.y())

        if self.on_dragged is not None:
            self.on_dragged(dx, dy)

        event.accept()
