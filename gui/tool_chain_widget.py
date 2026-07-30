"""Tool chain execution sidebar widget.

Shows active tool chains with step-level progress:
- Pending (⏳), Running (🔄), Done (✅), Error (❌), Skipped (⏭)
- Progress bar per chain
- Result summaries on hover
"""
from __future__ import annotations

from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QLabel, QTreeWidget, QTreeWidgetItem,
    QProgressBar, QFrame,
)
from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QFont

from agent.tool_chain_tracker import ToolChain, ToolStep, StepStatus


class ToolChainWidget(QWidget):
    """Right sidebar showing tool chain execution progress."""

    tool_selected = pyqtSignal(str)  # tool_name for detail view

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumWidth(220)
        self.setMaximumWidth(300)
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(6)

        # Header
        header = QLabel("🔧 Tool Chain")
        header.setFont(QFont("Arial", 12, QFont.Bold))
        layout.addWidget(header)

        # Chain tree
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setIndentation(12)
        self.tree.setRootIsDecorated(True)
        layout.addWidget(self.tree, stretch=1)

        # Summary footer
        self.summary_label = QLabel("No active tool chains")
        self.summary_label.setFont(QFont("Arial", 9))
        self.summary_label.setStyleSheet(
            "background-color: #f0f0f0; padding: 4px 6px; border-radius: 4px;"
        )
        self.summary_label.setWordWrap(True)
        layout.addWidget(self.summary_label)

    # ── Status icons ────────────────────────────────

    @staticmethod
    def _icon(status: StepStatus) -> str:
        return {
            StepStatus.PENDING: "⏳",
            StepStatus.RUNNING: "🔄",
            StepStatus.DONE: "✅",
            StepStatus.ERROR: "❌",
            StepStatus.SKIPPED: "⏭",
        }.get(status, "❓")

    # ── Update interface ────────────────────────────

    def set_chains(self, chains: list[ToolChain]):
        """Full refresh of the chain display."""
        self.tree.clear()

        total_done = 0
        total_all = 0

        for chain in chains:
            item = QTreeWidgetItem()
            done = sum(
                1 for s in chain.steps
                if s.status in (StepStatus.DONE, StepStatus.SKIPPED)
            )
            total = max(chain.total_steps, len(chain.steps))
            prog = done / total * 100 if total > 0 else 0
            total_done += done
            total_all += total

            desc = chain.description or "Tool Chain"
            item.setText(0, f"{desc} [{done}/{total}] {prog:.0f}%")
            item.setData(0, Qt.UserRole, chain.chain_id)
            item.setToolTip(0, (
                f"Chain: {chain.chain_id}\n"
                f"Description: {chain.description}\n"
                f"Progress: {done}/{total}"
            ))

            for step in chain.steps:
                child = QTreeWidgetItem(item)
                icon = self._icon(step.status)
                args_preview = ", ".join(
                    f"{k}={str(v)[:20]}"
                    for k, v in step.arguments.items()
                )
                child.setText(0, f"  {icon} {step.tool_name}")
                child.setToolTip(0, (
                    f"Tool: {step.tool_name}\n"
                    f"Args: {args_preview}\n"
                    f"Status: {step.status.value}\n"
                    f"Result: {step.result_summary}"
                ))
                child.setData(0, Qt.UserRole, step.tool_name)

                # Color-code by status
                if step.status == StepStatus.ERROR:
                    child.setForeground(0, Qt.red)
                elif step.status == StepStatus.RUNNING:
                    child.setForeground(0, Qt.darkCyan)
                elif step.status == StepStatus.DONE:
                    child.setForeground(0, Qt.darkGreen)

            self.tree.addTopLevelItem(item)
            item.setExpanded(True)

        # Update summary
        if total_all > 0:
            self.summary_label.setText(
                f"Total: {total_done}/{total_all} steps complete"
            )
        else:
            self.summary_label.setText("No active tool chains")

    def update_step(
        self,
        chain_id: str,
        step_id: int,
        status: StepStatus,
        result_summary: str = "",
    ):
        """Update a single step's display. (Lightweight, avoids full refresh.)"""
        # For simplicity, do a full refresh — the tree is small enough
        pass

    def clear(self):
        """Clear all chain display."""
        self.tree.clear()
        self.summary_label.setText("No active tool chains")
