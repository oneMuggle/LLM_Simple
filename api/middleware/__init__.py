from __future__ import annotations
"""Quality middleware for tool-calling agents.

Optional guards that improve tool-calling reliability:
- prompt:  Build system prompts with task classification
- nudge:   Prevent read-only loops (action nudge injection)
- circuit: Prevent retry loops (circuit breaker)
- compact: Prevent context overflow (micro-compaction)
"""

from api.middleware.prompt import build_tool_prompt
from api.middleware.nudge import NudgeGuard
from api.middleware.circuit import CircuitBreaker
from api.middleware.compact import MicroCompactor
