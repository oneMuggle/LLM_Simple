"""Confirmation dialogs for tool and session operations.

Provides standard dialogs for:
- Tool creation confirmation (show tool code, ask user to approve)
- Tool modification choice (edit original or save as new)
- Dangerous operation warnings
"""
from __future__ import annotations

from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QTextEdit, QDialogButtonBox, QRadioButton, QButtonGroup,
    QMessageBox,
)
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QFont


class ToolConfirmDialog(QDialog):
    """Confirmation dialog for newly created tools.

    Shows the tool name, description, and code preview.
    User can approve or reject.
    """

    def __init__(self, tool_name: str, tool_code: str, parent=None):
        super().__init__(parent)
        self.tool_name = tool_name
        self.tool_code = tool_code
        self._approved = False

        self.setWindowTitle(f"Confirm New Tool: {tool_name}")
        self.setMinimumSize(500, 400)
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        # Header
        header = QLabel(
            f"<b>New Tool Created by Agent</b><br>"
            f"Name: {self.tool_name}"
        )
        header.setWordWrap(True)
        layout.addWidget(header)

        # Warning
        warning = QLabel(
            "⚠ The tool code has passed security validation. "
            "Please review before approving."
        )
        warning.setStyleSheet("color: #856404; background-color: #fff3cd; "
                              "padding: 8px; border-radius: 4px;")
        warning.setWordWrap(True)
        layout.addWidget(warning)

        # Code preview
        code_label = QLabel("Tool Code:")
        code_label.setFont(QFont("monospace", 9))
        layout.addWidget(code_label)

        self.code_view = QTextEdit()
        self.code_view.setReadOnly(True)
        self.code_view.setFont(QFont("Courier New", 9))
        self.code_view.setPlainText(self.tool_code)
        self.code_view.setMaximumHeight(250)
        layout.addWidget(self.code_view)

        # Buttons
        btns = QDialogButtonBox()
        approve_btn = QPushButton("✅ Approve & Install")
        approve_btn.setStyleSheet(
            "background-color: #28a745; color: white; padding: 8px 16px; "
            "border-radius: 4px; font-weight: bold;"
        )
        approve_btn.clicked.connect(self._approve)

        reject_btn = QPushButton("❌ Reject")
        reject_btn.setStyleSheet(
            "background-color: #dc3545; color: white; padding: 8px 16px; "
            "border-radius: 4px;"
        )
        reject_btn.clicked.connect(self.reject)

        btns.addButton(approve_btn, QDialogButtonBox.AcceptRole)
        btns.addButton(reject_btn, QDialogButtonBox.RejectRole)
        layout.addWidget(btns)

    def _approve(self):
        self._approved = True
        self.accept()

    @property
    def approved(self) -> bool:
        return self._approved


class ModifyChoiceDialog(QDialog):
    """Dialog asking how to handle tool modification.

    Three choices:
    - Modify the original marketplace tool
    - Save as a new user tool
    - Cancel
    """

    MODIFY_ORIGINAL = "original"
    SAVE_AS_NEW = "new"
    CANCEL = "cancel"

    def __init__(self, tool_name: str, source: str = "marketplace", parent=None):
        super().__init__(parent)
        self.tool_name = tool_name
        self.tool_source = source
        self._choice = self.CANCEL

        self.setWindowTitle(f"Modify Tool: {tool_name}")
        self.setMinimumWidth(400)
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        label = QLabel(
            f"<b>How should '{self.tool_name}' be modified?</b><br>"
            f"Source: {self.tool_source}"
        )
        label.setWordWrap(True)
        layout.addWidget(label)

        self.group = QButtonGroup(self)

        self.radio_original = QRadioButton(
            "Modify the original (overwrites marketplace file)"
        )
        self.group.addButton(self.radio_original, 0)
        layout.addWidget(self.radio_original)

        self.radio_new = QRadioButton(
            "Save as a new user tool (original unchanged)"
        )
        self.radio_new.setChecked(True)
        self.group.addButton(self.radio_new, 1)
        layout.addWidget(self.radio_new)

        btns = QDialogButtonBox(
            QDialogButtonBox.Ok | QDialogButtonBox.Cancel
        )
        btns.accepted.connect(self._on_ok)
        btns.rejected.connect(self.reject)
        layout.addWidget(btns)

    def _on_ok(self):
        if self.radio_original.isChecked():
            self._choice = self.MODIFY_ORIGINAL
        else:
            self._choice = self.SAVE_AS_NEW
        self.accept()

    @property
    def choice(self) -> str:
        return self._choice


def confirm_dangerous_operation(
    parent, title: str, message: str
) -> bool:
    """Show a confirmation dialog for dangerous operations.

    Returns True if user confirms.
    """
    reply = QMessageBox.question(
        parent, title, message,
        QMessageBox.Yes | QMessageBox.No,
        QMessageBox.No,
    )
    return reply == QMessageBox.Yes
