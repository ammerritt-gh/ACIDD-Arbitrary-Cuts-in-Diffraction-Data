from __future__ import annotations

import pyqtgraph as pg
from PySide6.QtCore import Qt
from PySide6.QtGui import QCursor


class DraggableCutLine(pg.PlotCurveItem):
    """Plot curve item that supports dragging to translate a cut."""

    def __init__(self, view, on_dragged=None, on_clicked=None, **kwargs):
        super().__init__(**kwargs)
        self.view = view
        self.on_dragged = on_dragged
        self.on_clicked = on_clicked
        self._drag_active = False
        self._enabled = True
        self.setZValue(90)
        self.setAcceptedMouseButtons(Qt.MouseButton.LeftButton)
        self.setCursor(QCursor(Qt.CursorShape.OpenHandCursor))

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = enabled

    def mouseClickEvent(self, event):  # type: ignore[override]
        if not self._enabled or event.button() != Qt.MouseButton.LeftButton:
            event.ignore()
            return
        if self.on_clicked is not None:
            self.on_clicked()
        event.accept()

    def mouseDragEvent(self, event):  # type: ignore[override]
        if event.button() != Qt.MouseButton.LeftButton or not self._enabled or self.view is None:
            event.ignore()
            return

        if event.isStart():
            self._drag_active = True
            self.setCursor(QCursor(Qt.CursorShape.ClosedHandCursor))
            event.accept()
            return

        if event.isFinish():
            if self._drag_active:
                self.setCursor(QCursor(Qt.CursorShape.OpenHandCursor))
            self._drag_active = False
            event.accept()
            return

        if not self._drag_active:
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
