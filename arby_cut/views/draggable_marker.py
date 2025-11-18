"""
Draggable marker for use with pyqtgraph plots.
"""

from __future__ import annotations

import pyqtgraph as pg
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
        label_text: str | None = None,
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
        self.label_text = label_text
        self.label_item = None

        if isinstance(color, QColor):
            marker_color = QColor(color)
        elif color is None:
            marker_color = QColor(255, 0, 0)
        else:
            marker_color = QColor(*color)
        marker_color.setAlpha(255)

        # Visual styling
        self.setPen(QPen(marker_color, 2))
        fill = QColor(marker_color)
        fill.setAlpha(130)
        self.setBrush(QBrush(fill))
        
        # Make it movable
        self.setFlag(QGraphicsEllipseItem.GraphicsItemFlag.ItemIsMovable, True)
        self.setFlag(QGraphicsEllipseItem.GraphicsItemFlag.ItemSendsGeometryChanges, True)
        
        # Store the view for coordinate transformations
        self.view = None
        self.on_position_changed = None  # Callback for position changes
    
    def set_view(self, view):
        """Set the view for coordinate transformations."""
        self.view = view
        self._update_scene_position()
        if self.label_text and self.label_item is None and self.view is not None:
            self._create_label()
    
    def _update_scene_position(self):
        """Update the scene position based on data coordinates."""
        if self.view is not None:
            scene_pos = self.view.mapViewToScene(self.data_pos)
            self.setPos(scene_pos)
        if self.label_item is not None:
            self.label_item.setPos(self.data_pos)
    
    def _create_label(self):
        """Create a text label anchored to this marker."""
        if self.view is None or not self.label_text:
            return
        self.label_item = pg.TextItem(self.label_text, color=self.pen().color())
        self.label_item.setAnchor((0.5, 1.8))
        self.label_item.setZValue(100)
        self.view.addItem(self.label_item)
        self.label_item.setPos(self.data_pos)
    
    def cleanup(self):
        """Remove any auxiliary graphics created by the marker."""
        if self.label_item is not None and self.view is not None:
            self.view.removeItem(self.label_item)
        self.label_item = None
    
    def get_data_pos(self) -> tuple[float, float]:
        """Get the marker position in data coordinates."""
        return float(self.data_pos.x()), float(self.data_pos.y())
    
    def set_data_pos(self, x: float, y: float):
        """Set the marker position in data coordinates."""
        self.data_pos = QPointF(x, y)
        self._update_scene_position()
    
    def itemChange(self, change, value):
        """Handle item changes (e.g., position changes)."""
        if change == QGraphicsEllipseItem.GraphicsItemChange.ItemPositionChange and self.view is not None:
            # Convert scene position to data coordinates
            new_scene_pos = value
            new_data_pos = self.view.mapSceneToView(new_scene_pos)
            self.data_pos = new_data_pos
            if self.label_item is not None:
                self.label_item.setPos(self.data_pos)
            
            # Notify callback if set
            if self.on_position_changed is not None:
                self.on_position_changed(self)
        
        return super().itemChange(change, value)
    
    def mousePressEvent(self, event):
        """Handle mouse press events."""
        if event.button() == Qt.MouseButton.LeftButton:
            self.dragging = True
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
