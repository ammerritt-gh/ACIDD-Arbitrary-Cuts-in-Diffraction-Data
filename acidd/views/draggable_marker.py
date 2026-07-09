"""
Draggable marker for use with pyqtgraph plots.
"""

from __future__ import annotations

from typing import Callable


from PySide6.QtCore import Qt, QPointF
from PySide6.QtWidgets import QGraphicsEllipseItem
from PySide6.QtGui import QPen, QBrush, QColor


class DraggableMarker(QGraphicsEllipseItem):
    """A draggable marker that can be placed on a pyqtgraph plot."""

    def __init__(
        self,
        x: float,
        y: float,
        size: float = 10,
        parent=None,
        color: QColor | tuple[int, int, int] | None = None,
    ):
        """
        Initialize a draggable marker.

        Args:
            x, y: Initial position in data coordinates
            size: Marker diameter in pixels
            parent: Parent graphics item
        """
        radius = size / 2
        super().__init__(-radius, -radius, size, size, parent)

        self.data_pos = QPointF(x, y)
        self.size = size
        self.dragging = False
        self.role: str | None = None

        if isinstance(color, QColor):
            marker_color = QColor(color)
        elif color is None:
            marker_color = QColor(255, 0, 0)
        else:
            marker_color = QColor(*color)
        marker_color.setAlpha(255)

        # Visual styling
        self.set_marker_color(marker_color)
        
        # Make it movable
        self.setFlag(QGraphicsEllipseItem.GraphicsItemFlag.ItemIsMovable, True)
        self.setFlag(QGraphicsEllipseItem.GraphicsItemFlag.ItemSendsGeometryChanges, True)
        
        # Store the view for coordinate transformations
        self.view = None
        self.on_position_changed: Callable[[DraggableMarker], None] | None = None
        self.on_drag_start: Callable[[DraggableMarker], None] | None = None
    
    def set_view(self, view):
        """Set the view for coordinate transformations."""
        self.view = view
        self._update_scene_position()
    
    def _update_scene_position(self):
        """Update the scene position based on data coordinates."""
        if self.view is not None:
            scene_pos = self.view.mapViewToScene(self.data_pos)
            self.setPos(scene_pos)
    
    def cleanup(self):
        """
        Placeholder for API compatibility with other marker/graphics item APIs.
        No cleanup is required for DraggableMarker.
        """
        pass
    
    def get_data_pos(self) -> tuple[float, float]:
        """Get the marker position in data coordinates."""
        return float(self.data_pos.x()), float(self.data_pos.y())
    
    def set_data_pos(self, x: float, y: float):
        """Set the marker position in data coordinates."""
        self.data_pos = QPointF(x, y)
        self._update_scene_position()

    def set_marker_color(self, color: QColor, *, fill_opacity: int = 130, hollow: bool = False) -> None:
        """Update the marker's pen/brush colors."""
        outline = QColor(color)
        outline.setAlpha(255)
        self.setPen(QPen(outline, 2))
        fill = QColor(outline)
        if hollow:
            fill.setAlpha(0)
        else:
            fill.setAlpha(max(0, min(255, fill_opacity)))
        self.setBrush(QBrush(fill))

    def refresh_scene_position(self) -> None:
        """Recompute the scene position using the stored data coordinates."""
        self._update_scene_position()
    
    def itemChange(self, change, value):
        """Handle item changes (e.g., position changes)."""
        if change == QGraphicsEllipseItem.GraphicsItemChange.ItemPositionChange and self.view is not None:
            # Convert the proposed scene position to data coordinates.
            self.data_pos = self.view.mapSceneToView(value)

            # Notify callback if set. Orientation locks (H/V/L/T) may correct
            # ``data_pos`` here so the endpoint can't leave its constrained axis.
            if self.on_position_changed is not None:
                self.on_position_changed(self)

            # Return the (possibly corrected) position so the item is placed on the
            # constraint, not under the mouse -- otherwise the marker visually
            # detaches from the cut line while dragging.
            return self.view.mapViewToScene(self.data_pos)

        return super().itemChange(change, value)
    
    def mousePressEvent(self, event):
        """Handle mouse press events."""
        if event.button() == Qt.MouseButton.LeftButton:
            self.dragging = True
            if self.on_drag_start is not None:
                self.on_drag_start(self)
            event.accept()
        super().mousePressEvent(event)
    
    def mouseReleaseEvent(self, event):
        """Handle mouse release events."""
        if event.button() == Qt.MouseButton.LeftButton:
            self.dragging = False
            # Notify callback if set
            if self.on_position_changed is not None:
                self.on_position_changed(self)
            event.accept()
        super().mouseReleaseEvent(event)
    
    def mouseMoveEvent(self, event):
        """Handle mouse move events."""
        if self.dragging:
            super().mouseMoveEvent(event)
            event.accept()
        else:
            event.ignore()
