"""Unit tests for agent/context_manager.py — token estimation and compaction."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agent.context_manager import ContextManager, _rough_estimate


class TestTokenEstimation:
    """Token estimation accuracy."""

    def test_empty_messages(self):
        cm = ContextManager()
        assert cm.estimate_tokens([]) == 0

    def test_single_message(self):
        cm = ContextManager()
        msgs = [{"role": "user", "content": "Hello, world!"}]
        tokens = cm.estimate_tokens(msgs)
        assert tokens > 0
        # "Hello, world!" is 13 chars, /4 ≈ 3-4 tokens
        assert 1 <= tokens <= 8

    def test_system_and_user(self):
        cm = ContextManager()
        msgs = [
            {"role": "system", "content": "You are a helpful assistant."},
            {"role": "user", "content": "Write a function."},
        ]
        tokens = cm.estimate_tokens(msgs)
        assert tokens > 10

    def test_rough_estimate_helper(self):
        assert _rough_estimate("") == 0
        # round(5/4) = round(1.25) = 1, max(1, 1) = 1
        assert _rough_estimate("hello") >= 1
        # More chars = more tokens
        assert _rough_estimate("hello world " * 100) > _rough_estimate("hello")


class TestMicroCompact:
    """Micro-compaction strategy tests."""

    def test_short_content_not_compacted(self):
        cm = ContextManager()
        msgs = [{"role": "tool", "content": "Short result"}]
        result = cm._micro_compact(msgs)
        assert result[0]["content"] == "Short result"

    def test_long_read_output_truncated(self):
        cm = ContextManager()
        lines = [f"{i:>6}\tline {i} some content here" for i in range(1, 200)]
        content = "<<<TOOL_RESULT>>>\nTool: read_file\n" + "\n".join(lines)
        msgs = [{"role": "tool", "content": content}]
        result = cm._micro_compact(msgs)
        compacted = result[0]["content"]
        # Should contain truncation notice
        assert "truncated" in compacted.lower()
        # Should still have line numbers
        assert "line 1" in compacted
        assert "line 199" in compacted
        # Should be shorter than original
        assert len(compacted) < len(content)

    def test_long_directory_output_truncated(self):
        cm = ContextManager()
        lines = [f"[FILE] file_{i}.py" for i in range(1, 200)]
        content = "<<<TOOL_RESULT>>>\nTool: list_directory\n" + "\n".join(lines)
        msgs = [{"role": "tool", "content": content}]
        result = cm._micro_compact(msgs)
        compacted = result[0]["content"]
        assert "truncated" in compacted.lower()
        assert len(compacted) < len(content)

    def test_error_aware_truncation_keeps_errors(self):
        cm = ContextManager()
        lines = []
        for i in range(1, 100):
            lines.append(f"Processing step {i}...")
        lines.append("ERROR: Something went wrong at step 50")
        lines.append("Traceback (most recent call last):")
        lines.append("  File 'test.py', line 50, in <module>")
        lines.append("ValueError: invalid value")
        for i in range(102, 200):
            lines.append(f"Cleanup step {i}...")

        content = "<<<TOOL_RESULT>>>\nTool: run_python\n" + "\n".join(lines)
        msgs = [{"role": "tool", "content": content}]
        result = cm._micro_compact(msgs)
        compacted = result[0]["content"]
        # Should keep the error
        assert "ERROR" in compacted
        # Should be shorter
        assert len(compacted) < len(content)

    def test_generic_truncation(self):
        cm = ContextManager()
        # Create content > 2000 chars
        content = "<<<TOOL_RESULT>>>\nTool: unknown_tool\n" + ("x" * 5000)
        msgs = [{"role": "tool", "content": content}]
        result = cm._micro_compact(msgs)
        compacted = result[0]["content"]
        assert "truncated" in compacted.lower()
        assert len(compacted) < len(content)


class TestShouldCompact:
    """Compaction threshold logic."""

    def test_below_threshold_no_compact(self):
        cm = ContextManager(context_window=10000, compact_threshold_ratio=0.75)
        # ~100 chars → ~25 tokens → way below threshold (7500)
        msgs = [{"role": "user", "content": "Hello" * 25}]
        assert cm.should_compact(msgs) is False

    def test_above_threshold_should_compact(self):
        cm = ContextManager(context_window=100, compact_threshold_ratio=0.75)
        # Need >75 tokens → ~300 chars
        msgs = [{"role": "user", "content": "A" * 500}]
        assert cm.should_compact(msgs) is True


class TestSlidingWindow:
    """Sliding window compaction."""

    def test_keeps_system_prompt(self):
        cm = ContextManager(context_window=200, compact_threshold_ratio=0.5)
        msgs = [
            {"role": "system", "content": "IMPORTANT SYSTEM PROMPT"},
        ]
        for i in range(30):
            msgs.append({"role": "user", "content": f"message {i}" * 20})
        result = cm.compact(msgs)
        # System prompt should survive
        assert result[0]["role"] == "system"
        assert "IMPORTANT" in result[0]["content"]
        # Should be fewer messages
        assert len(result) < len(msgs)

    def test_recent_messages_kept(self):
        cm = ContextManager(context_window=200, compact_threshold_ratio=0.5)
        msgs = [{"role": "system", "content": "SYS"}]
        for i in range(30):
            msgs.append({"role": "user", "content": f"msg_{i}"})
        result = cm.compact(msgs)
        # Last message should be present
        last = result[-1]["content"]
        assert "msg_29" in last
