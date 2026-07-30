"""Token estimation, context analysis, and micro-compaction.

Ported from LLM_long_text_NetV2.1/modules/agent/context_manager.py.
Simplified: removed detailed analysis reports, kept core compaction logic.

Three-layer compaction strategy:
1. MicroCompact: per-tool strategic truncation (no LLM call)
2. Sliding window: keep system prompt + last N messages
3. LLM summary: fallback for extreme cases (requires API call, opt-in)
"""
from __future__ import annotations

import re
from typing import Any


# ── Per-file-type bytes-per-token ratios ──────────────────
_BYTES_PER_TOKEN: dict[str, float] = {
    ".json": 2.0, ".jsonl": 2.0, ".jsonc": 2.0,
    ".py": 3.5, ".ts": 3.5, ".js": 3.5, ".go": 3.5, ".rs": 3.5,
    ".toml": 2.5, ".yaml": 2.5, ".yml": 2.5,
    ".xml": 3.0, ".html": 3.5, ".css": 3.0,
    ".md": 4.0, ".txt": 4.0,
}

# ── Micro-compaction strategies per tool type ─────────────
_HEAD_TAIL_TOOLS = {"list_directory", "check_directory", "search_files"}
_HEAD_TAIL_HEAD = 50
_HEAD_TAIL_TAIL = 20

_ERROR_AWARE_TOOLS = {"run_shell", "run_python", "run_pytest"}
_ERROR_PATTERNS = (
    r"(?i)(error|exception|traceback|fail|abort|denied|refused|"
    r"cannot|could not|unable|invalid|missing|not found|"
    r"syntaxerror|typeerror|valueerror|attributeerror|"
    r"importerror|modulenotfounderror|keyerror|indexerror|"
    r"runtimeerror|permissionerror|filenotfounderror|"
    r"segmentation fault|bus error|killed|out of memory)"
)

_READ_TOOLS = {"read_file"}

MAX_RESULT_CHARS = 2000


def _rough_estimate(text: str, bytes_per_token: float = 4.0) -> int:
    """Character-based token estimation."""
    if not text:
        return 0
    return max(1, round(len(text) / bytes_per_token))


class ContextManager:
    """Estimates token usage and compacts message history when needed.

    Two-phase compaction:
    1. MicroCompact: strategic per-tool truncation (no LLM call)
    2. Sliding window: keep system + last N messages
    """

    def __init__(
        self,
        context_window: int = 131072,
        compact_threshold_ratio: float = 0.75,
    ):
        self.context_window = context_window
        self.compact_threshold = int(context_window * compact_threshold_ratio)
        self._last_compaction_tokens: int | None = None

    # ── Token estimation ────────────────────────────────

    def estimate_tokens(self, messages: list[dict[str, Any]]) -> int:
        """Rough token estimation for a message list."""
        total = 0
        for msg in messages:
            content = msg.get("content", "")
            if isinstance(content, str):
                total += _rough_estimate(content)
            elif isinstance(content, list):
                for block in content:
                    if isinstance(block, dict):
                        total += _rough_estimate(
                            block.get("text", "") or str(block)
                        )
            else:
                total += _rough_estimate(str(content))
        return total

    # ── Compaction ──────────────────────────────────────

    def should_compact(self, messages: list[dict[str, Any]]) -> bool:
        """Check if context exceeds compaction threshold."""
        return self.estimate_tokens(messages) > self.compact_threshold

    def compact(self, messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Two-phase compaction: MicroCompact → Sliding Window."""
        messages = self._micro_compact(messages)
        self._last_compaction_tokens = self.estimate_tokens(messages)

        if self.estimate_tokens(messages) <= self.compact_threshold:
            return messages

        return self._sliding_window_compact(messages)

    def _micro_compact(
        self, messages: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        """Apply per-tool-type strategic truncation to tool result messages."""
        for msg in messages:
            content = msg.get("content", "")
            if isinstance(content, str) and len(content) > MAX_RESULT_CHARS:
                msg["content"] = self._micro_compact_text(content)
            elif isinstance(content, list):
                for block in content:
                    if isinstance(block, dict) and block.get("type") == "tool_result":
                        c = block.get("content", "")
                        if isinstance(c, str) and len(c) > MAX_RESULT_CHARS:
                            block["content"] = self._micro_compact_text(c)
        return messages

    def _micro_compact_text(self, text: str) -> str:
        """Apply micro-compaction to a single text block."""
        if len(text) <= MAX_RESULT_CHARS:
            return text

        # Detect which tool produced this output
        tool_match = re.search(r'<<<TOOL_RESULT>>>\s*\nTool:\s*(\S+)', text)
        tool_name = tool_match.group(1) if tool_match else ""

        if tool_name in _READ_TOOLS:
            return self._truncate_read_output(text)
        elif tool_name in _ERROR_AWARE_TOOLS:
            return self._truncate_error_aware(text)
        elif tool_name in _HEAD_TAIL_TOOLS:
            return self._truncate_head_tail(text)
        else:
            return self._truncate_generic(text)

    def _truncate_read_output(self, text: str) -> str:
        """Truncate read_file output preserving line numbers."""
        lines = text.splitlines()
        if len(lines) <= 60:
            return text
        head_lines = max(20, len(lines) // 3)
        tail_lines = max(10, len(lines) // 6)
        kept = lines[:head_lines]
        skipped = len(lines) - head_lines - tail_lines
        kept.append(
            f"... ({skipped} lines truncated by micro-compaction) ..."
        )
        kept.extend(lines[-tail_lines:])
        return "\n".join(kept)

    def _truncate_error_aware(self, text: str) -> str:
        """Truncate shell/python output keeping head + error-context lines."""
        lines = text.splitlines()
        if len(lines) <= 30:
            return text

        head_chars = 1000
        head_len = 0
        head_lines = []
        for line in lines:
            head_lines.append(line)
            head_len += len(line) + 1
            if head_len >= head_chars:
                break

        remaining = lines[len(head_lines):]

        # Find error-context lines
        error_windows: set[int] = set()
        for i, line in enumerate(remaining):
            if re.search(_ERROR_PATTERNS, line):
                for j in range(max(0, i - 2), min(len(remaining), i + 4)):
                    error_windows.add(j)

        if not error_windows:
            kept_lines = head_lines
            kept_lines.append(
                f"... ({len(remaining)} lines truncated) ..."
            )
            kept_lines.extend(remaining[-10:])
            return "\n".join(kept_lines)

        result = list(head_lines)
        for i, line in enumerate(remaining):
            if i in error_windows:
                result.append(line)

        if len(result) < len(lines):
            result.append(
                f"... (total {len(lines)} lines, showing error-relevant sections) ..."
            )
            result.extend(lines[-5:])

        return "\n".join(result)

    def _truncate_head_tail(self, text: str) -> str:
        """Truncate directory listing / search output keeping head + tail."""
        lines = text.splitlines()
        if len(lines) <= _HEAD_TAIL_HEAD + _HEAD_TAIL_TAIL + 5:
            return text
        kept = lines[:_HEAD_TAIL_HEAD]
        skipped = len(lines) - _HEAD_TAIL_HEAD - _HEAD_TAIL_TAIL
        kept.append(
            f"... ({skipped} entries truncated) ..."
        )
        kept.extend(lines[-_HEAD_TAIL_TAIL:])
        return "\n".join(kept)

    def _truncate_generic(self, text: str) -> str:
        """Generic truncation: keep head + tail."""
        if len(text) <= MAX_RESULT_CHARS:
            return text
        half = MAX_RESULT_CHARS // 2
        skipped = len(text) - MAX_RESULT_CHARS
        return (
            text[:half]
            + f"\n\n... ({skipped} characters truncated) ...\n\n"
            + text[-half:]
        )

    def _sliding_window_compact(
        self, messages: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        """Fallback: keep system prompt + last 12 non-system messages."""
        system_msgs = [m for m in messages if m.get("role") == "system"]
        others = [m for m in messages if m.get("role") != "system"]
        recent = others[-12:]

        # Aggressively truncate tool results in kept messages
        for msg in recent:
            content = msg.get("content", "")
            if isinstance(content, str) and len(content) > 800:
                msg["content"] = content[:800] + "\n... (truncated for context)"

        return system_msgs + recent

    # ── Summary prompt builder (Layer 3, optional) ─────

    @staticmethod
    def build_summary_prompt(recent_messages: list[dict]) -> str:
        """Build a prompt for LLM-based conversation summarization.

        Used as a third layer when MicroCompact + sliding window aren't enough.
        The LLM generates a concise summary that replaces old messages.
        """
        return (
            "Summarize the conversation above in a structured way:\n"
            "1. What has been accomplished so far?\n"
            "2. What is the current task being worked on?\n"
            "3. What are the pending next steps?\n"
            "4. What key files have been modified?\n\n"
            "Keep the summary concise (under 300 words). "
            "Focus on information that would be essential for continuing the work."
        )
