#!/usr/bin/env python3
"""
LLM_Simple — PyQt5 AI Agent with tool-calling, session management,
tool marketplace, and tool chain visualization.

v3.0: requests-based API, session folders, context compaction,
      tool management, marketplace, tool chain tracker.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path
from typing import Optional

from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QTextEdit, QComboBox, QPushButton, QLabel, QDialog,
    QDialogButtonBox, QFormLayout, QLineEdit, QListWidget,
    QMessageBox, QStatusBar, QMenuBar, QAction, QSplitter,
)
from PyQt5.QtCore import Qt, QThread, pyqtSignal, QEvent
from PyQt5.QtGui import QFont

# ── Project path ─────────────────────────────────────
PROJECT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_ROOT))

from api.client import DeepSeekClient
from api.config import Config
from gui.chat_display import ChatDisplay
from gui.history_manager import HistoryManager, ContextSnapshot
from gui.session_widget import SessionWidget
from gui.tool_chain_widget import ToolChainWidget
from gui.confirm_dialogs import ToolConfirmDialog
from skills import SkillLoader, SkillTool
from tools import get_all_tools, execute_tool, register_tool, unregister_tool
from tools.manager import ToolManager
from tools.marketplace import ToolMarketplace
from agent.context_manager import ContextManager
from agent.tool_chain_tracker import ToolChainTracker, ToolChain, ToolStep, StepStatus
from prompts.system_prompt import SYSTEM_PROMPT as ENHANCED_SYSTEM_PROMPT
from api.middleware import build_tool_prompt

# ── Config paths ──────────────────────────────────────
CONFIG_DIR = PROJECT_ROOT
CONFIG_FILE = CONFIG_DIR / "config.json"

DEFAULT_PROFILE = {
    "name": "Internal Proxy",
    "api_key": "EMPTY",
    "base_url": "http://internal-llm-proxy/v1",
    "model": "deepseek-chat",
    "models": [
        "deepseek-chat",
        "deepseek-reasoner",
        "gpt-4o-mini",
    ],
    "temperature": 0.3,
    "reasoning_effort": "high",
}

SYSTEM_PROMPT = ENHANCED_SYSTEM_PROMPT


# ═══════════════════════════════════════════════════════
#  Config helpers
# ═══════════════════════════════════════════════════════

def load_config() -> dict:
    if CONFIG_FILE.exists():
        try:
            cfg = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
            if "profiles" not in cfg:
                cfg["profiles"] = {"default": dict(DEFAULT_PROFILE)}
            if "active" not in cfg:
                cfg["active"] = "default"
            if cfg["active"] not in cfg["profiles"]:
                cfg["active"] = next(iter(cfg["profiles"]), "default")
            return cfg
        except (json.JSONDecodeError, OSError):
            pass
    return {"profiles": {"default": dict(DEFAULT_PROFILE)}, "active": "default"}


def save_config(cfg: dict):
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    CONFIG_FILE.write_text(
        json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def active_profile(cfg: dict) -> dict:
    key = cfg.get("active", "default")
    prof = cfg.get("profiles", {}).get(key)
    if prof is None:
        first = next(iter(cfg.get("profiles", {}).values()), None)
        if first:
            return first
    return prof or DEFAULT_PROFILE


# ═══════════════════════════════════════════════════════
#  Streaming worker thread
# ═══════════════════════════════════════════════════════

class ChatWorker(QThread):
    """Background thread — multi-turn chat with tool calling and chain tracking.

    Uses synchronous requests (no asyncio). Emits signals for UI updates.
    """
    chunk_ready = pyqtSignal(str)
    thinking_done = pyqtSignal(str)
    status_msg = pyqtSignal(str)
    tool_started = pyqtSignal(str, dict)   # tool_name, arguments
    tool_finished = pyqtSignal(str, str)    # tool_name, result_summary
    finished = pyqtSignal(str)
    error = pyqtSignal(str)

    def __init__(
        self,
        profile: dict,
        messages: list[dict],
        tools: list[dict] | None = None,
        tool_handler: callable | None = None,
        tracker: ToolChainTracker | None = None,
    ):
        super().__init__()
        self.profile = dict(profile)
        self.messages = list(messages)
        self.tools = tools
        self.tool_handler = tool_handler
        self.tracker = tracker

    def _make_client(self) -> DeepSeekClient:
        return DeepSeekClient(
            api_key=self.profile.get("api_key", ""),
            base_url=self.profile.get("base_url", ""),
            model=self.profile.get("model", ""),
            temperature=self.profile.get("temperature", 0.3),
            timeout=180.0,
        )

    def run(self):
        try:
            client = self._make_client()
            kwargs = {
                "reasoning_effort": self.profile.get("reasoning_effort", "high"),
            }

            if self.tools and self.tool_handler:
                self._run_tool_loop(client, kwargs)
            else:
                self._run_streaming(client, kwargs)

        except Exception as e:
            self.error.emit(str(e))

    def _run_tool_loop(self, client, kwargs):
        """Multi-turn: call API with tools, execute tool_calls, repeat."""
        import json

        for turn in range(8):
            response = client.chat(
                self.messages, self.tools,
                tool_choice="auto", **kwargs,
            )

            if response is None:
                self.error.emit("API call failed")
                return

            if not response.tool_calls:
                if response.reasoning_content:
                    self.thinking_done.emit(response.reasoning_content)
                for chunk in self._chunk_text(response.content):
                    self.chunk_ready.emit(chunk)
                self.finished.emit(response.content)
                return

            # ── Execute tool calls ──
            from api.types import assistant_message_to_dict, tool_result_to_dict

            self.messages.append(assistant_message_to_dict(
                response.content, response.tool_calls, response.reasoning_content,
            ))

            for tc in response.tool_calls:
                self.status_msg.emit(f"Tool: {tc.name}")

                # Track tool start
                self.tool_started.emit(tc.name, dict(tc.arguments))

                raw = self.tool_handler(tc.name, dict(tc.arguments))

                # Handle skill inject pattern
                inject_msgs = []
                result_text = str(raw)
                try:
                    parsed = json.loads(raw) if isinstance(raw, str) else raw
                    if isinstance(parsed, dict) and "inject" in parsed:
                        inject_msgs = parsed.get("inject", [])
                        result_text = parsed.get("status", "ok")
                except (json.JSONDecodeError, TypeError):
                    pass

                # Track tool finished
                summary = result_text[:200].replace("\n", " ")
                if len(result_text) > 200:
                    summary += "..."
                self.tool_finished.emit(tc.name, summary)

                self.messages.append(tool_result_to_dict(tc.id, result_text))
                for inj in inject_msgs:
                    self.messages.append(inj)

        # Max turns — final non-tool call
        final = client.chat(self.messages, None, **kwargs)
        if final:
            for chunk in self._chunk_text(final.content):
                self.chunk_ready.emit(chunk)
            self.finished.emit(final.content)

    def _run_streaming(self, client, kwargs):
        """Simple streaming — no tools."""
        result = ""
        reasoning_parts: list[str] = []
        reasoning_emitted = False
        stream = client.chat_stream(self.messages, **kwargs)
        for chunk in stream:
            if chunk.startswith("[REASONING]"):
                reasoning_parts.append(chunk[11:])
            else:
                if not reasoning_emitted and reasoning_parts:
                    self.thinking_done.emit("".join(reasoning_parts))
                    reasoning_emitted = True
                self.chunk_ready.emit(chunk)
                result += chunk
        if not reasoning_emitted and reasoning_parts:
            self.thinking_done.emit("".join(reasoning_parts))
        self.finished.emit(result)

    @staticmethod
    def _chunk_text(text: str, size: int = 4):
        for i in range(0, len(text), size):
            yield text[i:i + size]


# ═══════════════════════════════════════════════════════
#  API Config Dialog
# ═══════════════════════════════════════════════════════

class ConfigDialog(QDialog):
    """API configuration dialog with internal/external mode switching."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.cfg = load_config()
        self.setWindowTitle("API Configuration")
        self.setMinimumWidth(550)
        self._build_ui()
        self._load_current()

    def _build_ui(self):
        layout = QVBoxLayout(self)

        # ── Network mode ──
        mode_row = QHBoxLayout()
        mode_row.addWidget(QLabel("Network Mode:"))
        self.mode_combo = QComboBox()
        self.mode_combo.addItem("Internal Proxy (no key required)", "internal")
        self.mode_combo.addItem("External / Public API", "external")
        self.mode_combo.currentIndexChanged.connect(self._on_mode_changed)
        mode_row.addWidget(self.mode_combo)
        mode_row.addStretch()
        layout.addLayout(mode_row)

        # ── Profile selector ──
        top = QHBoxLayout()
        top.addWidget(QLabel("Profile:"))
        self.profile_combo = QComboBox()
        self.profile_combo.setMinimumWidth(150)
        self.profile_combo.currentTextChanged.connect(self._on_profile_changed)
        top.addWidget(self.profile_combo)
        top.addStretch()

        self.new_btn = QPushButton("+ New")
        self.new_btn.clicked.connect(self._new_profile)
        top.addWidget(self.new_btn)

        self.del_btn = QPushButton("Delete")
        self.del_btn.clicked.connect(self._delete_profile)
        top.addWidget(self.del_btn)
        layout.addLayout(top)

        # ── Form ──
        form = QFormLayout()
        self.name_edit = QLineEdit()
        form.addRow("Display Name:", self.name_edit)

        self.api_key_edit = QLineEdit()
        self.api_key_edit.setPlaceholderText("(EMPTY for internal mode)")
        form.addRow("API Key:", self.api_key_edit)

        self.base_url_edit = QLineEdit()
        form.addRow("Base URL:", self.base_url_edit)

        self.model_edit = QLineEdit()
        form.addRow("Model:", self.model_edit)

        self.models_edit = QLineEdit()
        self.models_edit.setPlaceholderText("comma-separated")
        form.addRow("Model List:", self.models_edit)

        layout.addLayout(form)

        # ── Buttons ──
        btns = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        btns.accepted.connect(self._save_and_accept)
        btns.rejected.connect(self.reject)
        layout.addWidget(btns)

    def _load_current(self):
        self.profile_combo.blockSignals(True)
        self.profile_combo.clear()
        for key in self.cfg.get("profiles", {}):
            name = self.cfg["profiles"][key].get("name", key)
            self.profile_combo.addItem(f"{name}  ({key})", key)
        active = self.cfg.get("active", "default")
        idx = self.profile_combo.findData(active)
        if idx >= 0:
            self.profile_combo.setCurrentIndex(idx)
        self.profile_combo.blockSignals(False)
        self._on_profile_changed()

    def _on_mode_changed(self):
        mode = self.mode_combo.currentData()
        if mode == "internal":
            self.api_key_edit.setText("EMPTY")
            self.api_key_edit.setEnabled(False)
            if not self.base_url_edit.text():
                self.base_url_edit.setText("http://internal-llm-proxy/v1")
        else:
            self.api_key_edit.setEnabled(True)

    def _on_profile_changed(self):
        key = self.profile_combo.currentData()
        if not key:
            return
        prof = self.cfg.get("profiles", {}).get(key, DEFAULT_PROFILE)
        self.name_edit.setText(prof.get("name", ""))
        self.api_key_edit.setText(prof.get("api_key", ""))
        self.base_url_edit.setText(prof.get("base_url", ""))
        self.model_edit.setText(prof.get("model", ""))
        self.models_edit.setText(", ".join(prof.get("models", [])))

    def _new_profile(self):
        key, ok = QLineEdit.getText(self, "New Profile", "Profile key (e.g. my-openai):")
        if ok and key.strip():
            key = key.strip()
            self.cfg["profiles"][key] = dict(DEFAULT_PROFILE)
            self.cfg["profiles"][key]["name"] = key
            save_config(self.cfg)
            self._load_current()

    def _delete_profile(self):
        key = self.profile_combo.currentData()
        if not key or key == "default" or len(self.cfg.get("profiles", {})) <= 1:
            return
        reply = QMessageBox.question(self, "Confirm", f"Delete profile '{key}'?")
        if reply == QMessageBox.Yes:
            del self.cfg["profiles"][key]
            if self.cfg.get("active") == key:
                self.cfg["active"] = "default"
            save_config(self.cfg)
            self._load_current()

    def _save_and_accept(self):
        key = self.profile_combo.currentData()
        if not key:
            return
        prof = self.cfg["profiles"].get(key, {})
        prof["name"] = self.name_edit.text().strip() or key
        prof["api_key"] = self.api_key_edit.text().strip()
        prof["base_url"] = self.base_url_edit.text().strip()
        prof["model"] = self.model_edit.text().strip()
        prof["models"] = [
            m.strip() for m in self.models_edit.text().split(",") if m.strip()
        ]
        self.cfg["active"] = key
        save_config(self.cfg)
        self.accept()


# ═══════════════════════════════════════════════════════
#  Main Window
# ═══════════════════════════════════════════════════════

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.cfg = load_config()
        self.profile = active_profile(self.cfg)

        # ── New subsystems ──
        history_root = str(PROJECT_ROOT / "history")
        self.history = HistoryManager(history_root)
        self.context_mgr = ContextManager(context_window=131072)
        self.tool_mgr = ToolManager()
        self.marketplace = ToolMarketplace()
        self.tracker = ToolChainTracker()

        # ── Skill system ──
        self.skill_loader = SkillLoader()
        self.skill_loader.load_all()
        self.skill_tool = SkillTool(self.skill_loader)

        # ── Conversation state ──
        self.messages: list[dict] = [
            {"role": "system", "content": self._build_system_prompt()},
        ]
        self._current_chain_id = ""

        self._worker: Optional[ChatWorker] = None
        self._response_buf = ""
        self._processing = False

        self.setWindowTitle("LLM_Simple — AI Agent v3.0")
        self.setGeometry(100, 100, 1300, 750)
        self._build_ui()
        self.setup_menu()
        self.setup_styles()
        self._refresh_session_list()
        self._load_history_legacy_list()

        # Enter-to-send, Ctrl+Enter for newline
        self.input_edit.installEventFilter(self)

    # ── UI construction ──────────────────────────────

    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)

        # Three-panel layout: sessions | chat | tool chain
        splitter = QSplitter(Qt.Horizontal)
        main_layout = QHBoxLayout(central)
        main_layout.setContentsMargins(8, 8, 8, 8)
        main_layout.addWidget(splitter)

        # Left: Session panel
        left = self._create_left_panel()
        splitter.addWidget(left)

        # Center: Chat panel
        center = self._create_center_panel()
        splitter.addWidget(center)

        # Right: Tool chain panel
        right = self._create_right_panel()
        splitter.addWidget(right)

        splitter.setSizes([260, 720, 260])

        # Status bar
        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        self._update_status()

    def _create_left_panel(self):
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(6)

        # Session widget
        self.session_widget = SessionWidget(self.history)
        self.session_widget.session_selected.connect(self._on_session_selected)
        self.session_widget.session_created.connect(self._on_session_created)
        layout.addWidget(self.session_widget, stretch=2)

        # Separator
        sep = QLabel("─" * 20)
        sep.setStyleSheet("color: #ccc;")
        layout.addWidget(sep)

        # Skills list
        skill_label = QLabel("⚡ Skills")
        skill_label.setFont(QFont("Arial", 11, QFont.Bold))
        layout.addWidget(skill_label)

        self.skill_list = QListWidget()
        self.skill_list.setMaximumHeight(140)
        self.skill_list.itemDoubleClicked.connect(self._on_skill_double_clicked)
        layout.addWidget(self.skill_list)
        self._refresh_skill_list_ui()

        # Bottom buttons
        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(4)

        new_chat_btn = QPushButton("New Chat")
        new_chat_btn.clicked.connect(self._clear_chat)
        btn_layout.addWidget(new_chat_btn)

        layout.addLayout(btn_layout)
        return panel

    def _create_center_panel(self):
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setSpacing(8)

        # Chat display
        self.chat_view = QTextEdit()
        self.chat_view.setReadOnly(True)
        self.chat_view.setFont(QFont("Arial", 11))
        self.chat_view.setPlaceholderText("Chat history will appear here...")
        layout.addWidget(self.chat_view, stretch=4)

        # Control bar
        ctrl = self._create_control_bar()
        layout.addWidget(ctrl)

        # Agent status
        self.agent_status = QLabel("Agent Ready")
        self.agent_status.setFont(QFont("Arial", 9))
        self.agent_status.setStyleSheet(
            "background-color: #f0f0f0; padding: 4px 8px; border-radius: 4px;"
        )
        layout.addWidget(self.agent_status)

        # Input area
        inp = self._create_input_area()
        layout.addWidget(inp)

        return panel

    def _create_right_panel(self):
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(6)

        # Tool chain widget
        self.tool_chain_widget = ToolChainWidget()
        layout.addWidget(self.tool_chain_widget, stretch=1)

        return panel

    def _create_control_bar(self):
        bar = QWidget()
        row = QHBoxLayout(bar)
        row.setSpacing(8)
        row.setContentsMargins(0, 0, 0, 0)

        row.addWidget(QLabel("Model:"))
        self.model_combo = QComboBox()
        self.model_combo.setFont(QFont("Arial", 10))
        self.model_combo.setMinimumWidth(200)
        self._refresh_model_list()
        self.model_combo.currentTextChanged.connect(self._on_model_changed)
        row.addWidget(self.model_combo, stretch=1)

        self.config_btn = QPushButton("⚙ Config")
        self.config_btn.clicked.connect(self._open_config)
        row.addWidget(self.config_btn)

        self.clear_btn = QPushButton("Clear")
        self.clear_btn.clicked.connect(self._clear_chat)
        row.addWidget(self.clear_btn)

        return bar

    def _create_input_area(self):
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)

        self.input_edit = QTextEdit()
        self.input_edit.setMaximumHeight(100)
        self.input_edit.setFont(QFont("Arial", 11))
        self.input_edit.setPlaceholderText(
            "Enter to send | Ctrl+Enter for newline | /skill to invoke"
        )
        layout.addWidget(self.input_edit)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)

        self.send_btn = QPushButton("Send")
        self.send_btn.setMinimumHeight(36)
        self.send_btn.setMinimumWidth(80)
        btn_row.addStretch()
        btn_row.addWidget(self.send_btn)

        layout.addLayout(btn_row)
        return panel

    def setup_menu(self):
        menubar = self.menuBar()

        file_menu = menubar.addMenu("File")
        new_session_action = QAction("New Session...", self)
        new_session_action.triggered.connect(self._new_session_dialog)
        file_menu.addAction(new_session_action)

        settings_menu = menubar.addMenu("Settings")
        api_action = QAction("API Config...", self)
        api_action.triggered.connect(self._open_config)
        settings_menu.addAction(api_action)

        tools_menu = menubar.addMenu("Tools")
        marketplace_action = QAction("Browse Marketplace...", self)
        marketplace_action.triggered.connect(self._browse_marketplace)
        tools_menu.addAction(marketplace_action)
        refresh_tools_action = QAction("Reload User Tools", self)
        refresh_tools_action.triggered.connect(self._reload_user_tools)
        tools_menu.addAction(refresh_tools_action)

        help_menu = menubar.addMenu("Help")
        about_action = QAction("About", self)
        about_action.triggered.connect(
            lambda: QMessageBox.about(
                self, "LLM_Simple v3.0",
                "LLM_Simple v3.0\n\n"
                "AI Agent with tool-calling, session management,\n"
                "tool marketplace, and context compaction.\n\n"
                "Built on requests + PyQt5."
            )
        )
        help_menu.addAction(about_action)

    def setup_styles(self):
        self.setStyleSheet("""
            QMainWindow {
                background-color: #f5f5f5;
            }
            QTextEdit {
                background-color: white;
                border: 1px solid #ddd;
                border-radius: 4px;
                padding: 8px;
            }
            QListWidget {
                background-color: #f5f5f5;
                border: 1px solid #ddd;
                border-radius: 4px;
            }
            QListWidget::item:hover {
                background-color: #e0e0e0;
            }
            QListWidget::item:selected {
                background-color: #007BFF;
                color: white;
            }
            QPushButton {
                background-color: #007BFF;
                color: white;
                border: none;
                padding: 8px 12px;
                border-radius: 4px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #0056b3;
            }
            QPushButton:disabled {
                background-color: #6c757d;
            }
            QComboBox {
                padding: 6px;
                border: 1px solid #ddd;
                border-radius: 4px;
                background-color: white;
            }
            QComboBox QAbstractItemView {
                border: 1px solid #ddd;
                background-color: white;
                selection-background-color: #007BFF;
            }
            QComboBox::drop-down {
                border: none;
            }
            QTreeWidget {
                background-color: #f5f5f5;
                border: 1px solid #ddd;
                border-radius: 4px;
            }
            QTreeWidget::item:hover {
                background-color: #e0e0e0;
            }
            QTreeWidget::item:selected {
                background-color: #007BFF;
                color: white;
            }
            QMenuBar {
                background-color: #f8f8f8;
                border-bottom: 1px solid #ddd;
            }
            QStatusBar {
                background-color: #f0f0f0;
                border-top: 1px solid #ddd;
            }
        """)

    def eventFilter(self, obj, event):
        if obj == self.input_edit and event.type() == QEvent.KeyPress:
            key = event.key()
            if key == Qt.Key_Return or key == Qt.Key_Enter:
                if event.modifiers() & Qt.ControlModifier:
                    cursor = self.input_edit.textCursor()
                    cursor.insertText("\n")
                    self.input_edit.setTextCursor(cursor)
                    return True
                else:
                    self._send_message()
                    return True
        return super().eventFilter(obj, event)

    # ── System prompt ────────────────────────────────

    def _build_system_prompt(self) -> str:
        """Build system prompt with skills and workspace injected."""
        base = SYSTEM_PROMPT
        skills = self.skill_loader.list_visible()
        if skills:
            lines = ["\n## Available Skills\n"]
            for s in skills:
                lines.append(f"- **/{s.name}**: {s.description}")
                if s.argument_hint:
                    lines.append(f"  Usage: /{s.name} {s.argument_hint}")
            base += "\n".join(lines)
            base += "\n\nTo invoke a skill, the user types /skill-name."

        # Add resume context if available
        resume = self.history.build_resume_prompt()
        if resume:
            base += f"\n\n{resume}"

        return base

    # ── Skill helpers ────────────────────────────────

    def _refresh_skill_list_ui(self):
        self.skill_loader.load_all()
        self.skill_list.clear()
        for skill in self.skill_loader.list_all():
            hint = f" — {skill.argument_hint}" if skill.argument_hint else ""
            self.skill_list.addItem(f"/{skill.name}{hint}")
            self.skill_list.item(self.skill_list.count() - 1).setToolTip(
                f"{skill.description}\nWhen: {skill.when_to_use}"
            )

    def _on_skill_double_clicked(self, item):
        text = item.text().split(" — ")[0] + " "
        self.input_edit.insertPlainText(text)
        self.input_edit.setFocus()

    def _handle_skill_command(self, text: str) -> str | None:
        parts = text.strip().split(maxsplit=1)
        cmd = parts[0]
        if not cmd.startswith("/"):
            return None

        skill_name = cmd[1:]
        skill = self.skill_loader.get(skill_name)
        if not skill:
            return None

        args_str = parts[1] if len(parts) > 1 else ""
        args = {}
        if args_str:
            for token in args_str.split():
                if "=" in token:
                    k, v = token.split("=", 1)
                    args[k] = v
                else:
                    if skill.arguments:
                        args[skill.arguments[0]] = token

        prompt = skill.invoke_prompt(args)
        return (
            f"[Skill: {skill.name}]\n"
            f"Description: {skill.description}\n"
            f"{'─' * 40}\n\n"
            f"{prompt}"
        )

    # ── Model / Config ───────────────────────────────

    def _refresh_model_list(self):
        self.model_combo.blockSignals(True)
        self.model_combo.clear()
        models = self.profile.get("models", [])
        current = self.profile.get("model", "")
        if not models and current:
            models = [current]
        for m in models:
            self.model_combo.addItem(m)
        if current in models:
            self.model_combo.setCurrentText(current)
        self.model_combo.blockSignals(False)

    def _update_status(self):
        key = self.cfg.get("active", "default")
        name = self.profile.get("name", key)
        model = self.profile.get("model", "")
        session = self.history.active_session or "(no session)"
        self.status_bar.showMessage(
            f"Profile: {name}  |  Model: {model}  |  Session: {session}"
        )

    # ── Session management ───────────────────────────

    def _refresh_session_list(self):
        self.session_widget.refresh()

    def _on_session_selected(self, session_name: str, chat_file: str):
        """User clicked a session or chat file in the session widget."""
        # Save current chat first
        if self.messages and len(self.messages) > 1:
            self._save_snapshot()
            self.history.save_current_chat()

        self.history.switch_session(session_name)

        if chat_file:
            loaded = self.history.load_chat(chat_file, session_name)
            if loaded:
                self.chat_view.clear()
                self.messages = [
                    {"role": "system", "content": self._build_system_prompt()}
                ]
                for record in loaded:
                    role = record.get("role", "user")
                    content = record.get("content", "")
                    ChatDisplay.format_message(role, content, self.chat_view)
                    if role in ("user", "assistant", "tool"):
                        self.messages.append(record)
                self.agent_status.setText(
                    f"Loaded: {session_name}/{chat_file}"
                )

        # Load context snapshot for resume
        snapshot = self.history.load_context_snapshot()
        if snapshot:
            self.agent_status.setText(
                f"Session '{session_name}' — "
                f"Completed: {len(snapshot.completed_tasks)}, "
                f"Pending: {len(snapshot.pending_tasks)}"
            )

        self._update_status()

    def _on_session_created(self, session_name: str):
        self.agent_status.setText(f"Created session: {session_name}")
        self._update_status()

    def _new_session_dialog(self):
        """Menu action: create new session."""
        from PyQt5.QtWidgets import QInputDialog
        name, ok = QInputDialog.getText(
            self, "New Session", "Session name:"
        )
        if ok and name.strip():
            self.history.create_session(name.strip())
            self._refresh_session_list()
            self._clear_chat()
            self.agent_status.setText(f"New session: {name.strip()}")

    def _save_snapshot(self):
        """Build and save a context snapshot from current state."""
        import hashlib

        snapshot = ContextSnapshot(
            system_prompt_hash=hashlib.md5(
                self._build_system_prompt().encode()
            ).hexdigest()[:12],
            workspace=str(PROJECT_ROOT),
            active_skills=[s.name for s in self.skill_loader.list_visible()],
            user_tools=self.tool_mgr.scan_user_tools(),
            conversation_summary="",
            completed_tasks=[],
            pending_tasks=[],
            key_files_modified=[],
            tool_call_stats={},
        )
        self.history.save_context_snapshot(snapshot)

    # ── Legacy history list ──────────────────────────

    def _load_history_legacy_list(self):
        """Legacy: populate history list for backward compatibility."""
        # Legacy history list is now handled by SessionWidget
        pass

    def _load_history_list(self):
        """Legacy: kept for compatibility."""
        self._refresh_session_list()

    # ── Actions ──────────────────────────────────────

    def _send_message(self):
        text = self.input_edit.toPlainText().strip()
        if not text:
            return
        if self._worker and self._worker.isRunning():
            return

        self._processing = True
        self.agent_status.setText("Processing...")
        self.send_btn.setEnabled(False)
        self.input_edit.clear()

        # Check for /skill command
        full_text = text
        skill_prompt = self._handle_skill_command(text)
        if skill_prompt:
            full_text = skill_prompt

        # Display user message
        ChatDisplay.format_message("user", text, self.chat_view)
        self.messages.append({"role": "user", "content": full_text})

        # Save to history
        self.history.add_record({"role": "user", "content": text})

        # Context compaction check
        if self.context_mgr.should_compact(self.messages):
            self.agent_status.setText("Compacting context...")
            self.messages = self.context_mgr.compact(self.messages)
            self.agent_status.setText(
                f"Context compacted to ~{self.context_mgr.estimate_tokens(self.messages):,} tokens"
            )

        # Build tools: file/shell/web + SkillTool + agent tools
        tools = get_all_tools(workspace=str(PROJECT_ROOT))
        if self.skill_loader.list_visible():
            tools.append(self.skill_tool.definition)
        # Add marketplace + tool management tools
        tools.extend(self.marketplace.get_agent_tool_definitions())
        tools.extend(self.tool_mgr.get_agent_tool_definitions())

        tool_handler = self._make_tool_handler()

        # Clear tracker for new message
        self.tracker.clear()
        self.tool_chain_widget.clear()

        # Start worker
        self._response_buf = ""
        self._worker = ChatWorker(
            self.profile, self.messages,
            tools=tools if tools else None,
            tool_handler=tool_handler,
            tracker=self.tracker,
        )
        self._worker.chunk_ready.connect(self._on_chunk)
        self._worker.thinking_done.connect(self._on_thinking_done)
        self._worker.status_msg.connect(self._on_status)
        self._worker.tool_started.connect(self._on_tool_started)
        self._worker.tool_finished.connect(self._on_tool_finished)
        self._worker.finished.connect(self._on_finished)
        self._worker.error.connect(self._on_error)
        self._worker.start()
        self.status_bar.showMessage("Generating...")

    def _make_tool_handler(self):
        """Create a handler for all tools including marketplace and tool management."""
        import json
        loader = self.skill_loader
        tool_mgr = self.tool_mgr
        marketplace = self.marketplace

        def handle_tool(name: str, args: dict) -> str:
            # ── Skill invocation ──
            if name == "invoke_skill":
                skill_name = args.get("skill", "")
                skill = loader.get(skill_name)
                if not skill:
                    names = ", ".join(s.name for s in loader.list_visible())
                    return json.dumps({
                        "status": f"Error: Unknown skill '{skill_name}'. Available: {names}",
                    })
                # LLM sometimes serializes nested dicts as JSON strings
                # — normalize before handing to invoke_prompt.
                inner_args = args.get("args") or {}
                if isinstance(inner_args, str):
                    try:
                        inner_args = json.loads(inner_args)
                        if not isinstance(inner_args, dict):
                            inner_args = {}
                    except (json.JSONDecodeError, TypeError):
                        inner_args = {}
                prompt = skill.invoke_prompt(inner_args)
                return json.dumps({
                    "status": f"Skill '{skill.name}' loaded.",
                    "inject": [{
                        "role": "user",
                        "content": (
                            f"<system-reminder>\nSkill '{skill.name}' activated.\n"
                            f"Follow the instructions below.\n</system-reminder>\n\n{prompt}"
                        ),
                    }],
                }, ensure_ascii=False)

            # ── Tool creation ──
            elif name == "create_tool":
                tool_code = args.get("tool_code", "")
                tool_name = args.get("tool_name", "")
                if not tool_code or not tool_name:
                    return "ERROR: tool_code and tool_name are required"
                success, msg = tool_mgr.create_tool(tool_code, tool_name)
                if success:
                    # Load and register
                    result = tool_mgr.load_tool(tool_name)
                    if result:
                        definition, execute_fn = result
                        # Build executor wrapper
                        def make_executor(fn):
                            return lambda n, a: fn(a)
                        register_tool(definition, make_executor(execute_fn))
                    return f"SUCCESS: {msg}\n(Use confirm_tool to approve execution)"
                return f"FAILED: {msg}"

            # ── List user tools ──
            elif name == "list_user_tools":
                names = tool_mgr.scan_user_tools()
                if not names:
                    return "No user-created tools installed. Use create_tool to create one, or browse_marketplace to find pre-built tools."
                lines = ["Installed user tools:"]
                for n in names:
                    info = tool_mgr.get_tool_info(n)
                    desc = info.description if info else "No description"
                    confirmed = "✓" if (info and info.is_confirmed) else "⏳"
                    lines.append(f"  [{confirmed}] {n}: {desc[:80]}")
                return "\n".join(lines)

            # ── Marketplace browse ──
            elif name == "browse_marketplace":
                category = args.get("category", "")
                keyword = args.get("keyword", "")
                if keyword:
                    entries = marketplace.search(keyword)
                    header = f"Marketplace search results for '{keyword}':"
                elif category:
                    entries = marketplace.list_tools(category)
                    header = f"Marketplace tools in category '{category}':"
                else:
                    entries = marketplace.list_tools()
                    header = f"Marketplace tools ({len(entries)} available):"

                if not entries:
                    return f"{header}\nNo tools found."

                lines = [header]
                cats = {}
                for e in entries:
                    cats.setdefault(e.category, []).append(e)

                for cat, tools in cats.items():
                    lines.append(f"\n  [{cat}]")
                    for t in tools:
                        lines.append(
                            f"    • {t.display_name} ({t.name}) — {t.description[:100]}"
                        )
                return "\n".join(lines)

            # ── Marketplace install ──
            elif name == "install_marketplace_tool":
                tool_name = args.get("tool_name", "")
                if not tool_name:
                    return "ERROR: tool_name is required"
                success, msg = marketplace.install(tool_name)
                if success:
                    # Reload and register
                    tool_mgr.reload()
                    result = tool_mgr.load_tool(tool_name)
                    if result:
                        definition, execute_fn = result
                        def make_executor2(fn):
                            return lambda n, a: fn(a)
                        register_tool(definition, make_executor2(execute_fn))
                    return f"SUCCESS: {msg}"
                return f"FAILED: {msg}"

            # ── All other tools ──
            else:
                return execute_tool(name, args)

        return handle_tool

    # ── Worker signal handlers ───────────────────────

    def _on_status(self, msg: str):
        self.agent_status.setText(msg)

    def _on_tool_started(self, tool_name: str, arguments: dict):
        """Track tool chain start."""
        self._current_chain_id = self.tracker.on_tool_start(tool_name, arguments)
        self.tool_chain_widget.set_chains(self.tracker.get_active_chains())

    def _on_tool_finished(self, tool_name: str, result_summary: str):
        """Track tool chain completion."""
        if self._current_chain_id:
            chains = self.tracker._chains
            chain = chains.get(self._current_chain_id)
            if chain and chain.steps:
                last_step = chain.steps[-1]
                is_error = "error" in result_summary.lower()
                self.tracker.complete_step(
                    self._current_chain_id, last_step.step_id,
                    result_summary, is_error=is_error,
                )
        self.tool_chain_widget.set_chains(self.tracker.get_active_chains())

    def _on_chunk(self, text: str):
        if not self._response_buf:
            ChatDisplay.format_message("assistant", "", self.chat_view)
        cursor = self.chat_view.textCursor()
        cursor.movePosition(cursor.End)
        cursor.insertText(text)
        self.chat_view.setTextCursor(cursor)
        self.chat_view.ensureCursorVisible()
        self._response_buf += text

    def _on_thinking_done(self, text: str):
        if not text.strip():
            return
        preview = text.strip().replace("\n", " ")[:120]
        cursor = self.chat_view.textCursor()
        cursor.movePosition(cursor.End)
        fmt = cursor.charFormat()
        fmt.setForeground(Qt.gray)
        cursor.insertText(f"\n[thinking] {preview}")
        if len(text) > 120:
            cursor.insertText("...")
        cursor.insertText("\n")
        self.chat_view.setTextCursor(cursor)

    def _on_finished(self, result: str):
        self._processing = False
        self.send_btn.setEnabled(True)
        if result:
            cursor = self.chat_view.textCursor()
            cursor.movePosition(cursor.End)
            cursor.insertText("\n\n")
            self.chat_view.setTextCursor(cursor)

            self.messages.append({"role": "assistant", "content": result})
            self.history.add_record({"role": "assistant", "content": result})
            self.history.save_current_chat()
            self._save_snapshot()
            self.agent_status.setText("Agent Ready")
        self._worker = None
        self._update_status()
        # Final tool chain update
        self.tool_chain_widget.set_chains(self.tracker.get_active_chains())

    def _on_error(self, err: str):
        self._processing = False
        self.send_btn.setEnabled(True)
        ChatDisplay.format_message("system", f"Error: {err}", self.chat_view)
        self._worker = None
        self._update_status()
        self.agent_status.setText("Agent Ready")

    def _on_model_changed(self, model: str):
        if model and model != self.profile.get("model", ""):
            self.profile["model"] = model
            key = self.cfg.get("active", "default")
            if key in self.cfg.get("profiles", {}):
                self.cfg["profiles"][key]["model"] = model
            save_config(self.cfg)
            self._update_status()

    def _open_config(self):
        dlg = ConfigDialog(self)
        if dlg.exec_() == QDialog.Accepted:
            self.cfg = load_config()
            self.profile = active_profile(self.cfg)
            self._refresh_model_list()
            self._update_status()

    def _clear_chat(self):
        self.chat_view.clear()
        self.messages = [{"role": "system", "content": self._build_system_prompt()}]
        self._response_buf = ""
        self._processing = False
        self.send_btn.setEnabled(True)
        self.agent_status.setText("Agent Ready")
        if self._worker and self._worker.isRunning():
            self._worker.terminate()
            self._worker = None
        self._refresh_skill_list_ui()
        self.tracker.clear()
        self.tool_chain_widget.clear()
        self._update_status()

    def _browse_marketplace(self):
        """Menu action: show marketplace tools."""
        tools = self.marketplace.list_tools()
        msg = "Tool Marketplace\n\n" + "\n".join(
            f"[{t.category}] {t.display_name} ({t.name}): {t.description[:80]}"
            for t in tools
        )
        QMessageBox.information(self, "Tool Marketplace", msg)

    def _reload_user_tools(self):
        """Menu action: reload user tools."""
        self.tool_mgr.reload()
        for name in self.tool_mgr.scan_user_tools():
            result = self.tool_mgr.load_tool(name)
            if result:
                definition, execute_fn = result
                def make_executor(fn):
                    return lambda n, a: fn(a)
                register_tool(definition, make_executor(execute_fn))
        self.agent_status.setText(
            f"User tools reloaded: {len(self.tool_mgr.scan_user_tools())} found"
        )

    def _on_history_clicked(self, item):
        """Legacy: load history by index."""
        # Now delegates to session widget
        pass

    def keyPressEvent(self, event):
        """Esc to stop agent."""
        if event.key() == Qt.Key_Escape and self._processing:
            if self._worker and self._worker.isRunning():
                self._worker.terminate()
            self._processing = False
            self.send_btn.setEnabled(True)
            self.agent_status.setText("Agent Ready (stopped)")
            return
        super().keyPressEvent(event)

    def closeEvent(self, event):
        if self._worker and self._worker.isRunning():
            self._worker.terminate()
        # Save snapshot before closing
        if self.messages and len(self.messages) > 1:
            self._save_snapshot()
            self.history.save_current_chat()
        super().closeEvent(event)


# ═══════════════════════════════════════════════════════
#  Entry point
# ═══════════════════════════════════════════════════════

def main():
    app = QApplication(sys.argv)
    app.setApplicationName("LLM_Simple")
    app.setStyle("Fusion")

    if not CONFIG_FILE.exists():
        save_config({
            "profiles": {"default": dict(DEFAULT_PROFILE)},
            "active": "default",
        })

    window = MainWindow()
    window.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
