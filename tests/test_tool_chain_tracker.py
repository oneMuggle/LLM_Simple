"""Unit tests for agent/tool_chain_tracker.py — execution tracking."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agent.tool_chain_tracker import (
    ToolChainTracker, ToolChain, ToolStep, StepStatus,
)


class TestToolChainTracker:
    """Chain creation and step tracking."""

    def setup_method(self):
        self.tracker = ToolChainTracker()

    def test_create_chain(self):
        chain_id = self.tracker.create_chain("Test task")
        assert chain_id == "chain_1"
        chain = self.tracker._chains[chain_id]
        assert chain.description == "Test task"

    def test_create_chain_with_planned_steps(self):
        planned = [
            {"tool": "read_file", "args": {"file_path": "test.py"}},
            {"tool": "edit_file", "args": {"file_path": "test.py"}},
            {"tool": "check_syntax", "args": {"file_path": "test.py"}},
        ]
        chain_id = self.tracker.create_chain(
            "Code change", planned_steps=planned
        )
        chain = self.tracker._chains[chain_id]
        assert chain.total_steps == 3
        assert len(chain.steps) == 3
        assert chain.steps[0].tool_name == "read_file"
        assert chain.steps[1].tool_name == "edit_file"

    def test_start_step(self):
        self.tracker.create_chain("Task")
        step_id = self.tracker.start_step(
            "chain_1", "read_file", {"file_path": "README.md"}
        )
        assert step_id == 1
        chain = self.tracker._chains["chain_1"]
        assert len(chain.steps) == 1
        step = chain.steps[0]
        assert step.status == StepStatus.RUNNING
        assert step.tool_name == "read_file"
        assert step.arguments["file_path"] == "README.md"
        assert step.started_at > 0

    def test_complete_step(self):
        self.tracker.create_chain("Task")
        sid = self.tracker.start_step("chain_1", "write_file", {})
        self.tracker.complete_step("chain_1", sid, "File written successfully")
        chain = self.tracker._chains["chain_1"]
        step = chain.steps[0]
        assert step.status == StepStatus.DONE
        assert "File written" in step.result_summary
        assert chain.completed_steps == 1

    def test_complete_step_error(self):
        self.tracker.create_chain("Error task")
        sid = self.tracker.start_step("chain_1", "run_python", {})
        self.tracker.complete_step(
            "chain_1", sid, "ERROR: Syntax error at line 42", is_error=True
        )
        chain = self.tracker._chains["chain_1"]
        step = chain.steps[0]
        assert step.status == StepStatus.ERROR
        assert "Syntax error" in step.error_message

    def test_skip_step(self):
        self.tracker.create_chain(
            "Skip task",
            planned_steps=[
                {"tool": "step1"},
                {"tool": "step2"},
            ],
        )
        self.tracker.skip_step("chain_1", 1, "Not needed")
        self.tracker.skip_step("chain_1", 2, "Also not needed")
        chain = self.tracker._chains["chain_1"]
        assert all(s.status == StepStatus.SKIPPED for s in chain.steps)

    def test_progress_calculation(self):
        # Don't use planned_steps — just use start_step
        self.tracker.create_chain("Progress")
        self.tracker.start_step("chain_1", "a", {})
        self.tracker.complete_step("chain_1", 1, "done")
        self.tracker.start_step("chain_1", "b", {})
        self.tracker.complete_step("chain_1", 2, "done")
        self.tracker.start_step("chain_1", "c", {})
        self.tracker.complete_step("chain_1", 3, "done")
        self.tracker.start_step("chain_1", "d", {})
        # 3 of 4 done
        assert self.tracker.get_chain_progress("chain_1") == 0.75
        self.tracker.complete_step("chain_1", 4, "done")
        assert self.tracker.get_chain_progress("chain_1") == 1.0

    def test_get_active_chains(self):
        self.tracker.create_chain("Active task")
        self.tracker.start_step("chain_1", "tool_a", {})
        active = self.tracker.get_active_chains()
        assert len(active) == 1
        # Complete it
        self.tracker.complete_step("chain_1", 1, "done")
        # Now it should have 1 completed out of 1 planned (total_steps=0)
        # Actually after completing, completed=1, total_steps=1 so it's done
        assert self.tracker.get_chain_progress("chain_1") == 1.0

    def test_summary(self):
        self.tracker.create_chain("Read and write")
        self.tracker.start_step("chain_1", "read_file", {})
        # Before completion → chain is active, summary should mention it
        summary_before = self.tracker.get_summary()
        assert "Read and write" in summary_before
        # Complete the step
        self.tracker.complete_step("chain_1", 1, "content here")
        # After all steps complete, no active chains remain
        summary_after = self.tracker.get_summary()
        assert "No active tool chains" in summary_after

    def test_clear(self):
        self.tracker.create_chain("To clear")
        self.tracker.clear()
        assert len(self.tracker._chains) == 0
        assert self.tracker.get_summary() == "No active tool chains"

    def test_auto_track(self):
        """Auto-create chains on tool_start."""
        chain_id = self.tracker.on_tool_start(
            "read_file", {"file_path": "x.py"}
        )
        assert chain_id == "chain_1"
        chain = self.tracker._chains[chain_id]
        assert len(chain.steps) == 1
        assert chain.steps[0].status == StepStatus.RUNNING

        # Second tool call should use same chain
        chain_id2 = self.tracker.on_tool_start(
            "edit_file", {"file_path": "x.py"}
        )
        assert chain_id2 == "chain_1"
        assert len(self.tracker._chains[chain_id2].steps) == 2

    def test_on_tool_done(self):
        chain_id = self.tracker.on_tool_start("write_file", {})
        step_id = self.tracker._chains[chain_id].steps[-1].step_id
        self.tracker.on_tool_done(chain_id, step_id, "SUCCESS: Written")
        chain = self.tracker._chains[chain_id]
        assert chain.steps[-1].status == StepStatus.DONE

    def test_on_tool_done_error(self):
        chain_id = self.tracker.on_tool_start("bad_tool", {})
        step_id = self.tracker._chains[chain_id].steps[-1].step_id
        self.tracker.on_tool_done(
            chain_id, step_id, "ERROR: Something failed"
        )
        chain = self.tracker._chains[chain_id]
        assert chain.steps[-1].status == StepStatus.ERROR
