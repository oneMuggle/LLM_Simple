"""Session list widget — left sidebar component for session management.

Features:
- Collapsible session folders with chat files
- New/delete/rename session actions
- Session metadata display (message count, last active)
- Active session indicator
"""
from __future__ import annotations

from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel,
    QTreeWidget, QTreeWidgetItem, QMenu, QInputDialog,
    QMessageBox,
)
from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QFont, QIcon


class SessionWidget(QWidget):
    """Left sidebar widget for session management."""

    session_selected = pyqtSignal(str, str)   # session_name, chat_file
    session_created = pyqtSignal(str)          # session_name
    session_deleted = pyqtSignal(str)          # session_name
    new_chat_requested = pyqtSignal()

    def __init__(self, history_manager, parent=None):
        super().__init__(parent)
        self.history = history_manager
        self.setMinimumWidth(220)
        self.setMaximumWidth(300)
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(6)

        # ── Header ──
        header = QLabel("📁 Sessions")
        header.setFont(QFont("Arial", 12, QFont.Bold))
        layout.addWidget(header)

        # ── Session tree ──
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setIndentation(16)
        self.tree.setRootIsDecorated(True)
        self.tree.itemClicked.connect(self._on_item_clicked)
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._on_context_menu)
        layout.addWidget(self.tree, stretch=1)

        # ── Buttons ──
        btn_row = QHBoxLayout()
        btn_row.setSpacing(4)

        new_session_btn = QPushButton("+ New")
        new_session_btn.setToolTip("Create a new session folder")
        new_session_btn.clicked.connect(self._new_session)
        btn_row.addWidget(new_session_btn)

        delete_btn = QPushButton("🗑")
        delete_btn.setToolTip("Delete selected session")
        delete_btn.setMaximumWidth(36)
        delete_btn.clicked.connect(self._delete_session)
        btn_row.addWidget(delete_btn)

        btn_row.addStretch()
        layout.addLayout(btn_row)

    # ── Public API ────────────────────────────────────

    def refresh(self):
        """Reload the session tree from the history manager."""
        self.tree.clear()
        sessions = self.history.list_sessions()

        active = self.history.active_session

        for session in sessions:
            item = QTreeWidgetItem()
            name = session.display_name or session.name
            count = session.message_count
            active_mark = " ●" if session.name == active else ""
            item.setText(0, f"📂 {name}{active_mark}  ({count})")
            item.setData(0, Qt.UserRole, session.name)
            item.setData(0, Qt.UserRole + 1, "session")
            item.setToolTip(0, (
                f"Session: {name}\n"
                f"Last active: {session.last_active[:16]}\n"
                f"Messages: {session.message_count}\n"
                f"Model: {session.model}"
            ))

            # Add chat files as children
            for chat_file in session.chat_files:
                child = QTreeWidgetItem(item)
                display = chat_file.replace("chat_", "").replace(".json", "")
                child.setText(0, f"📄 {display}")
                child.setData(0, Qt.UserRole, chat_file)
                child.setData(0, Qt.UserRole + 1, "chat")

            self.tree.addTopLevelItem(item)
            if session.name == active:
                item.setExpanded(True)

    # ── Event handlers ────────────────────────────────

    def _on_item_clicked(self, item, column):
        item_type = item.data(0, Qt.UserRole + 1)
        session_name = item.data(0, Qt.UserRole)

        if item_type == "session":
            # Clicking a session folder shows its info
            parent = item
            while parent:
                name = parent.data(0, Qt.UserRole)
                if parent.data(0, Qt.UserRole + 1) == "session":
                    session_name = name
                    break
                parent = parent.parent() if hasattr(parent, 'parent') else None
            if not session_name:
                return
            # Select the most recent chat or empty string
            sessions = self.history._index.get("sessions", {})
            info = sessions.get(session_name, {})
            chat_files = info.get("chat_files", [])
            latest = chat_files[-1] if chat_files else ""
            self.session_selected.emit(session_name, latest)

        elif item_type == "chat":
            # Find parent session
            parent = item.parent()
            if parent is None:
                return
            session_name = parent.data(0, Qt.UserRole) or ""
            chat_file = item.data(0, Qt.UserRole) or ""
            self.session_selected.emit(session_name, chat_file)

    def _on_context_menu(self, pos):
        item = self.tree.itemAt(pos)
        if not item:
            return

        item_type = item.data(0, Qt.UserRole + 1)
        menu = QMenu(self)

        if item_type == "session":
            rename_action = menu.addAction("Rename Session")
            delete_action = menu.addAction("Delete Session")
            action = menu.exec_(self.tree.viewport().mapToGlobal(pos))

            if action == rename_action:
                self._rename_session(item)
            elif action == delete_action:
                self._delete_session()

    def _new_session(self):
        name, ok = QInputDialog.getText(
            self, "New Session",
            "Session name (e.g., 'Refactor Auth Module'):"
        )
        if ok and name.strip():
            self.history.create_session(name.strip())
            self.refresh()
            self.session_created.emit(name.strip())

    def _delete_session(self):
        item = self.tree.currentItem()
        if not item:
            return

        # Find the session parent
        if item.data(0, Qt.UserRole + 1) == "chat":
            item = item.parent()
            if not item:
                return

        session_name = item.data(0, Qt.UserRole) or ""
        if not session_name:
            return

        reply = QMessageBox.question(
            self, "Delete Session",
            f"Delete session '{session_name}' and all its conversations?\n"
            "This cannot be undone.",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply == QMessageBox.Yes:
            self.history.delete_session(session_name)
            self.refresh()
            self.session_deleted.emit(session_name)

    def _rename_session(self, item):
        old_name = item.data(0, Qt.UserRole) or ""
        new_name, ok = QInputDialog.getText(
            self, "Rename Session",
            "New name:",
            text=old_name,
        )
        if ok and new_name.strip() and new_name.strip() != old_name:
            self.history.rename_session(old_name, new_name.strip())
            self.refresh()
