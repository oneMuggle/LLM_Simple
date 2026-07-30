"""Micro-compaction — strategic truncation of tool results.

When the context window is nearly full, intelligently truncate tool results
instead of losing information entirely:

- read_file:        preserve line numbers, keep first 1/3 + last 1/6
- run_shell/python:  keep head + error-context lines
- list_directory:    keep first 50 + last 20
- generic:           keep first half + last half of max_chars

Extracted from context_manager.py — the parts that actually matter.
"""
from __future__ import annotations

import re
from typing import Any

_ERROR_PATTERN = re.compile(
    r"(?i)(error|exception|traceback|fail|denied|refused|"
    r"cannot|could not|unable|invalid|missing|not found|"
    r"syntaxerror|typeerror|valueerror|attributeerror|"
    r"importerror|modulenotfounderror|keyerror|indexerror|"
    r"runtimeerror|permissionerror|filenotfounderror|"
    r"segmentation fault|bus error|killed|out of memory)"
)

MAX_RESULT_CHARS = 2000
HEAD_LINES = 30
TAIL_LINES = 15


class MicroCompactor:
    """Estimate tokens, detect context overflow, and compact tool results."""

    def __init__(self, context_window: int = 131072, threshold_ratio: float = 0.75):
        self.context_window = context_window
        self.threshold = int(context_window * threshold_ratio)

    # ── Token estimation ──────────────────────────

    def estimate_tokens(self, messages: list[dict[str, Any]]) -> int:
        """Rough token count estimation (chars / 4)."""
        total = 0
        for msg in messages:
            content = msg.get("content", "")
            if isinstance(content, str):
                total += max(1, len(content) // 4)
            elif isinstance(content, list):
                for block in content:
                    text = block.get("text", "") or str(block)
                    total += max(1, len(text) // 4)
        return total

    def should_compact(self, messages: list[dict[str, Any]]) -> bool:
        """Check if context exceeds the compaction threshold."""
        return self.estimate_tokens(messages) > self.threshold

    # ── Strategic truncation ──────────────────────

    def compact_tool_result(self, result: str, tool_name: str = "") -> str:
        """Strategically truncate a tool result based on its type."""
        if len(result) <= MAX_RESULT_CHARS:
            return result

        if tool_name == "read_file":
            return self._truncate_read(result)
        elif tool_name in ("run_shell", "run_python", "run_pytest"):
            return self._truncate_error_aware(result)
        elif tool_name in ("list_directory", "check_directory", "search_files"):
            return self._truncate_head_tail(result)
        else:
            return self._truncate_generic(result)

    def _truncate_read(self, text: str) -> str:
        """Truncate read_file output preserving line numbers.

        Keep first ~1/3 of lines + last ~1/6 of lines.
        Line numbers are preserved for the model to reference.
        """
        lines = text.splitlines()
        if len(lines) <= 80:
            return text

        head = max(20, len(lines) // 3)
        tail = max(10, len(lines) // 6)
        kept = lines[:head]
        kept.append(
            f"... ({len(lines) - head - tail} lines truncated) ..."
        )
        kept.extend(lines[-tail:])
        return "\n".join(kept)

    def _truncate_error_aware(self, text: str) -> str:
        """Truncate shell/python output keeping head + error context.

        Errors are the most valuable diagnostic information — always keep
        2 lines before and 3 lines after each error match.
        """
        lines = text.splitlines()
        if len(lines) <= HEAD_LINES + 10:
            return text

        # Always keep the first HEAD_LINES
        head = lines[:HEAD_LINES]

        # Scan remaining lines for error patterns
        remaining = lines[HEAD_LINES:]
        error_windows: set[int] = set()
        for i, line in enumerate(remaining):
            if _ERROR_PATTERN.search(line):
                for j in range(max(0, i - 2), min(len(remaining), i + 4)):
                    error_windows.add(j)

        if not error_windows:
            # No errors — just head + tail
            result = list(head)
            skipped = len(lines) - HEAD_LINES - TAIL_LINES
            if skipped > 0:
                result.append(f"... ({skipped} lines skipped, no errors detected) ...")
            result.extend(lines[-TAIL_LINES:])
            return "\n".join(result)

        # Build result: head + error windows
        result = list(head)
        last_included = -100
        for i in sorted(error_windows):
            if i - last_included > 5:
                result.append(f"... ({i - last_included - 1} lines skipped) ...")
            result.append(remaining[i])
            last_included = i

        # Always include last few lines
        if last_included < len(remaining) - 3:
            result.append(f"... ({len(remaining) - last_included - 1} lines after last error) ...")
            result.extend(lines[-min(5, len(lines)):])

        return "\n".join(result)

    def _truncate_head_tail(self, text: str) -> str:
        """Truncate directory listing / search output keeping head + tail."""
        lines = text.splitlines()
        if len(lines) <= 80:
            return text

        kept = lines[:50]
        kept.append(f"... ({len(lines) - 70} entries truncated) ...")
        kept.extend(lines[-20:])
        return "\n".join(kept)

    def _truncate_generic(self, text: str) -> str:
        """Generic truncation: keep first half + last half."""
        half = MAX_RESULT_CHARS // 2
        return (
            text[:half]
            + f"\n\n... ({len(text) - MAX_RESULT_CHARS} characters truncated) ...\n\n"
            + text[-half:]
        )
