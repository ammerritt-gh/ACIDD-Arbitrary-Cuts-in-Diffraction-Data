from __future__ import annotations

from PySide6.QtWidgets import (
    QDockWidget, QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel, QFrame,
    QListWidget
)
from PySide6.QtCore import Qt


def create_file_dock(parent) -> QDockWidget:
    """Create the file workspace dock and attach widgets to `parent`.

    The dock hosts the list of loaded files (the "workspace") with Add/Remove
    controls. The function assigns `file_list_widget`, `add_files_btn`,
    `remove_files_btn`, and `status_label` attributes on the parent so the rest of
    the application can drive them.
    """
    dock = QDockWidget("Files", parent)
    # Keep the historical objectName so any saved dock layout still matches.
    dock.setObjectName("FileInformationDock")
    dock.setAllowedAreas(Qt.DockWidgetArea.LeftDockWidgetArea | Qt.DockWidgetArea.RightDockWidgetArea)
    dock.setFeatures(
        QDockWidget.DockWidgetFeature.DockWidgetMovable
        | QDockWidget.DockWidgetFeature.DockWidgetFloatable
        | QDockWidget.DockWidgetFeature.DockWidgetClosable
    )

    widget = QWidget()
    layout = QVBoxLayout()

    button_row = QHBoxLayout()
    parent.add_files_btn = QPushButton("Add files")
    parent.add_files_btn.setToolTip("Add one or more .img files to the workspace")
    parent.remove_files_btn = QPushButton("Remove")
    parent.remove_files_btn.setToolTip("Remove the selected file(s) from the workspace")
    button_row.addWidget(parent.add_files_btn)
    button_row.addWidget(parent.remove_files_btn)
    layout.addLayout(button_row)

    parent.file_list_widget = QListWidget()
    parent.file_list_widget.setSelectionMode(QListWidget.SelectionMode.ExtendedSelection)
    parent.file_list_widget.setToolTip("Double-click a file to open it")
    layout.addWidget(parent.file_list_widget)

    line = QFrame()
    line.setFrameShape(QFrame.Shape.HLine)
    line.setFrameShadow(QFrame.Shadow.Sunken)
    layout.addWidget(line)

    parent.status_label = QLabel("No file loaded. Add files, then double-click one to open it.")
    parent.status_label.setWordWrap(True)
    layout.addWidget(parent.status_label)

    widget.setLayout(layout)
    dock.setWidget(widget)
    parent.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, dock)

    # Wire workspace interactions to the parent's handlers.
    parent.add_files_btn.clicked.connect(parent._on_add_files_clicked)
    parent.remove_files_btn.clicked.connect(parent._on_remove_files_clicked)
    parent.file_list_widget.itemDoubleClicked.connect(parent._on_workspace_item_activated)

    return dock
