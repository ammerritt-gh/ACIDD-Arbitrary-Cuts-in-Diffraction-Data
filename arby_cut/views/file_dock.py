from __future__ import annotations

from PySide6.QtWidgets import (
    QDockWidget, QWidget, QVBoxLayout, QPushButton, QLabel, QFrame, QTextEdit
)
from PySide6.QtCore import Qt


def create_file_dock(parent) -> QDockWidget:
    """Create the File Information dock and attach widgets to `parent`.

    The function assigns `status_label` and `details_text` attributes on the
    parent so the rest of the application can update them.
    """
    dock = QDockWidget("File Information", parent)
    dock.setObjectName("FileInformationDock")
    dock.setAllowedAreas(Qt.DockWidgetArea.LeftDockWidgetArea | Qt.DockWidgetArea.RightDockWidgetArea)
    dock.setFeatures(
        QDockWidget.DockWidgetFeature.DockWidgetMovable
        | QDockWidget.DockWidgetFeature.DockWidgetFloatable
        | QDockWidget.DockWidgetFeature.DockWidgetClosable
    )

    widget = QWidget()
    layout = QVBoxLayout()

    load_btn = QPushButton("Load .img File")
    load_btn.clicked.connect(parent.load_file)
    layout.addWidget(load_btn)

    # Add cracker file button
    load_cracker_btn = QPushButton("Load Cracker File")
    load_cracker_btn.clicked.connect(parent.load_cracker_file)
    layout.addWidget(load_cracker_btn)

    parent.status_label = QLabel("No file loaded. Click the button to select an .img file.")
    parent.status_label.setWordWrap(True)
    layout.addWidget(parent.status_label)

    line = QFrame()
    line.setFrameShape(QFrame.Shape.HLine)
    line.setFrameShadow(QFrame.Shadow.Sunken)
    layout.addWidget(line)

    parent.details_text = QTextEdit()
    parent.details_text.setReadOnly(True)
    parent.details_text.setPlainText("Load an image to see metadata, statistics, and interactively inspect pixels.")
    layout.addWidget(parent.details_text)

    widget.setLayout(layout)
    dock.setWidget(widget)
    parent.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, dock)
    return dock
