"""Action Nudge — prevents the model from getting stuck in read-only loops.

When the user asked to CREATE/WRITE something but the model only performs
read operations (read_file, search_files, list_directory), inject a nudge
message to push the model toward execution.

Extracted from agent_loop.py:_maybe_nudge().
"""
from __future__ import annotations

# Tools that only read (no side effects)
_PASSIVE_READ_TOOLS = frozenset({
    "read_file",
    "list_directory",
    "check_directory",
    "search_files",
    "check_syntax",
    "get_current_time",
    "get_system_info",
})

# Keywords that indicate the user wants ACTION (not just information)
_ACTION_KEYWORDS = [
    "写", "创建", "新建", "生成", "制作", "修改", "改正", "修复",
    "实现", "开发", "构建", "运行", "执行", "测试",
    "总结", "概括", "整理", "翻译", "转换",
    "write", "create", "generate", "make", "build",
    "fix", "modify", "change", "implement", "develop",
    "run", "execute", "test", "summarize", "translate",
]

_NUDGE = (
    "Stop reading. You have gathered enough information. "
    "Now COMPLETE the user's request — use write_file, edit_file, "
    "or run_python to produce the output. Do NOT read more files. "
    "Take action NOW."
)


class NudgeGuard:
    """Monitor tool calls and inject action prompts when the model is stuck reading."""

    def __init__(self):
        self._passive_streak = 0

    def check(self, user_message: str, tool_calls: list[dict]) -> Optional[str]:
        """Return a nudge message if the model is stuck in passive mode.

        Checks two conditions:
        1. User message contains action keywords (write/create/modify/etc.)
        2. ALL tool calls are passive reads (read_file/search_files/list_directory)

        Returns None if no nudge is needed.
        """
        # Check if user asked for action
        msg_lower = user_message.lower()
        wants_action = any(kw.lower() in msg_lower for kw in _ACTION_KEYWORDS)
        if not wants_action:
            self._passive_streak = 0
            return None

        # Check if ALL tool calls are passive reads
        names = set()
        for tc in tool_calls:
            fn = tc.get("function", tc)
            names.add(fn.get("name", ""))
        all_passive = names and names.issubset(_PASSIVE_READ_TOOLS)

        if all_passive:
            self._passive_streak += 1
            if self._passive_streak >= 1:
                return _NUDGE
        else:
            self._passive_streak = 0

        return None

    def reset(self):
        self._passive_streak = 0
