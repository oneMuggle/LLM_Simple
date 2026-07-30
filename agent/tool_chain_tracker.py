"""Tool chain execution tracker.

Tracks multi-step tool chains: which tools are called, in what order,
their execution status, and results. Provides progress information
for the sidebar UI.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class StepStatus(Enum):
    PENDING = "pending"
    RUNNING = "running"
    DONE = "done"
    ERROR = "error"
    SKIPPED = "skipped"


@dataclass
class ToolStep:
    """A single step in a tool chain."""
    step_id: int
    tool_name: str
    arguments: dict[str, Any] = field(default_factory=dict)
    status: StepStatus = StepStatus.PENDING
    result_summary: str = ""
    result_full: str = ""
    started_at: float = 0.0
    finished_at: float = 0.0
    error_message: str = ""


@dataclass
class ToolChain:
    """A chain of related tool steps."""
    chain_id: str
    description: str = ""
    steps: list[ToolStep] = field(default_factory=list)
    total_steps: int = 0
    completed_steps: int = 0


class ToolChainTracker:
    """Track tool chain execution state for UI display."""

    def __init__(self):
        self._chains: dict[str, ToolChain] = {}
        self._counter = 0

    def create_chain(
        self, description: str, planned_steps: list[dict] | None = None
    ) -> str:
        """Create a new tool chain. Returns chain_id."""
        self._counter += 1
        chain_id = f"chain_{self._counter}"
        chain = ToolChain(
            chain_id=chain_id,
            description=description,
        )
        if planned_steps:
            chain.total_steps = len(planned_steps)
            for i, step_info in enumerate(planned_steps):
                chain.steps.append(ToolStep(
                    step_id=i + 1,
                    tool_name=step_info.get("tool", "unknown"),
                    arguments=step_info.get("args", {}),
                ))
        self._chains[chain_id] = chain
        return chain_id

    def start_step(
        self, chain_id: str, tool_name: str, arguments: dict
    ) -> int:
        """Mark a step as started. Returns step_id."""
        chain = self._chains.get(chain_id)
        if chain is None:
            return -1

        step = ToolStep(
            step_id=len(chain.steps) + 1,
            tool_name=tool_name,
            arguments=arguments,
            status=StepStatus.RUNNING,
            started_at=time.time(),
        )
        chain.steps.append(step)
        chain.total_steps = max(chain.total_steps, len(chain.steps))
        return step.step_id

    def complete_step(
        self,
        chain_id: str,
        step_id: int,
        result: str,
        is_error: bool = False,
    ):
        """Mark a step as completed."""
        chain = self._chains.get(chain_id)
        if chain is None:
            return

        for step in chain.steps:
            if step.step_id == step_id:
                step.status = StepStatus.ERROR if is_error else StepStatus.DONE
                step.finished_at = time.time()
                # Truncate result for summary
                result_preview = result[:200].replace("\n", " ")
                step.result_summary = result_preview + (
                    "..." if len(result) > 200 else ""
                )
                step.result_full = result
                if is_error:
                    step.error_message = result[:500]
                chain.completed_steps += 1
                break

    def skip_step(self, chain_id: str, step_id: int, reason: str = ""):
        """Mark a step as skipped."""
        chain = self._chains.get(chain_id)
        if chain is None:
            return
        for step in chain.steps:
            if step.step_id == step_id:
                step.status = StepStatus.SKIPPED
                step.result_summary = reason or "Skipped"
                break

    def get_active_chains(self) -> list[ToolChain]:
        """Get chains with running or pending steps."""
        active = []
        for chain in self._chains.values():
            has_active = any(
                s.status in (StepStatus.RUNNING, StepStatus.PENDING)
                for s in chain.steps
            )
            if has_active or (
                chain.completed_steps > 0
                and chain.completed_steps < chain.total_steps
            ):
                active.append(chain)
        return active

    def get_chain_progress(self, chain_id: str) -> float:
        """Get completion progress (0.0 ~ 1.0)."""
        chain = self._chains.get(chain_id)
        if chain is None or chain.total_steps == 0:
            return 0.0
        return chain.completed_steps / chain.total_steps

    def get_summary(self) -> str:
        """Get a text summary of current tool chain state."""
        chains = self.get_active_chains()
        if not chains:
            return "No active tool chains"

        lines = []
        for chain in chains:
            done = sum(
                1 for s in chain.steps if s.status == StepStatus.DONE
            )
            running = [
                s for s in chain.steps if s.status == StepStatus.RUNNING
            ]
            prog = self.get_chain_progress(chain.chain_id)
            lines.append(
                f"{chain.description}: {done}/{chain.total_steps} "
                f"({prog:.0%})"
            )
            for step in running:
                args_preview = ", ".join(
                    f"{k}={str(v)[:30]}"
                    for k, v in step.arguments.items()
                )
                lines.append(f"  → {step.tool_name}({args_preview})")

        return "\n".join(lines)

    def clear(self):
        """Clear all chains."""
        self._chains.clear()
        self._counter = 0

    # ── Auto-track from ChatWorker events ──────────

    def on_tool_start(self, tool_name: str, arguments: dict) -> str:
        """Auto-create a chain when a tool starts executing.

        If no active chain exists, creates one. Returns chain_id.
        """
        active = self.get_active_chains()
        if active:
            chain_id = active[-1].chain_id
        else:
            chain_id = self.create_chain("Tool Execution")

        self.start_step(chain_id, tool_name, arguments)
        return chain_id

    def on_tool_done(self, chain_id: str, step_id: int, result: str):
        """Record tool execution result."""
        is_error = "error" in result.lower()
        self.complete_step(chain_id, step_id, result, is_error=is_error)
