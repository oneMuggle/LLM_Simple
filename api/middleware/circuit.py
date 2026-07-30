"""Circuit Breaker — blocks repeated tool calls with identical arguments.

When a tool call fails and the model retries with the exact same arguments
3+ times, this breaker blocks it and forces the model to try a different
approach instead of looping forever.

Extracted from agent_loop.py circuit breaker logic.
"""
from __future__ import annotations


class CircuitBreaker:
    """Detect and break infinite retry loops on tool calls."""

    def __init__(self, max_repeats: int = 3):
        self._call_counts: dict[tuple, int] = {}
        self.max_repeats = max_repeats

    def check(self, tool_name: str, arguments: dict) -> Optional[str]:
        """Check if this exact call has been repeated too many times.

        Returns a block message string if the call should be blocked,
        or None if the call is allowed.
        """
        call_key = (tool_name, str(sorted(arguments.items())))
        self._call_counts[call_key] = self._call_counts.get(call_key, 0) + 1
        count = self._call_counts[call_key]

        if count > self.max_repeats:
            return (
                f"CIRCUIT BREAKER: '{tool_name}' called {count} times "
                f"with identical arguments. This tool is BLOCKED. "
                f"Try a DIFFERENT approach — different arguments or "
                f"a different tool. Diagnose the root cause before retrying."
            )

        return None

    def mark_success(self, tool_name: str, arguments: dict):
        """Reset counter when a call succeeds (the loop was broken)."""
        call_key = (tool_name, str(sorted(arguments.items())))
        self._call_counts[call_key] = 0

    def reset(self):
        """Reset all counters."""
        self._call_counts.clear()
