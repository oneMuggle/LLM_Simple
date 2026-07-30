"""Type definitions for API interactions."""
from __future__ import annotations
from typing import Optional

from dataclasses import dataclass, field
from typing import Any


@dataclass
class ToolCall:
    """A single tool call from the model."""
    id: str
    name: str
    arguments: dict[str, Any] = field(default_factory=dict)


@dataclass
class ChatResponse:
    """Normalized response from the API."""
    content: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    reasoning_content: str = ""          # DeepSeek V4 thinking mode
    usage: dict[str, int] = field(default_factory=dict)  # prompt/completion/total tokens


def assistant_message_to_dict(
    content: str,
    tool_calls: Optional[list[ToolCall]] = None,
    reasoning_content: str = "",
) -> dict[str, Any]:
    """Build an assistant message dict in OpenAI format.

    Note: function.arguments must be a JSON string per OpenAI API spec.
    """
    import json
    msg: dict[str, Any] = {"role": "assistant", "content": content}
    if reasoning_content:
        msg["reasoning_content"] = reasoning_content
    if tool_calls:
        msg["tool_calls"] = [
            {
                "id": tc.id,
                "type": "function",
                "function": {
                    "name": tc.name,
                    "arguments": json.dumps(tc.arguments, ensure_ascii=False),
                },
            }
            for tc in tool_calls
        ]
    return msg


def tool_result_to_dict(tool_call_id: str, content: str) -> dict[str, Any]:
    """Build a tool result message dict in OpenAI format."""
    return {"role": "tool", "tool_call_id": tool_call_id, "content": content}
