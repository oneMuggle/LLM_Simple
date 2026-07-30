#!/usr/bin/env python3
"""Example 2: Function calling with tools."""
import asyncio
import json
import sys
sys.path.insert(0, "..")

from api import DeepSeekClient
from api.middleware import build_tool_prompt

# ── Define tools in OpenAI format ─────────────────

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "get_weather",
            "description": "Get current weather for a city",
            "parameters": {
                "type": "object",
                "properties": {
                    "city": {
                        "type": "string",
                        "description": "City name in English or Chinese",
                    },
                },
                "required": ["city"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "calculate",
            "description": "Evaluate a mathematical expression",
            "parameters": {
                "type": "object",
                "properties": {
                    "expression": {
                        "type": "string",
                        "description": "Math expression, e.g. '(2+3)*4'",
                    },
                },
                "required": ["expression"],
            },
        },
    },
]


# ── Tool handler ──────────────────────────────────

def handle_tool(name: str, args: dict) -> str:
    """Execute a tool and return its result as a string."""
    if name == "get_weather":
        city = args.get("city", "")
        return json.dumps({
            "city": city,
            "temperature": 22,
            "condition": "sunny",
            "humidity": "45%",
        }, ensure_ascii=False)

    elif name == "calculate":
        try:
            result = eval(args["expression"])
            return str(result)
        except Exception as e:
            return f"Error: {e}"

    return f"Unknown tool: {name}"


# ── Main ──────────────────────────────────────────

async def main():
    client = DeepSeekClient()

    messages = [
        {"role": "system", "content": build_tool_prompt()},
        {"role": "user", "content": "北京今天天气怎么样？顺便帮我算一下 123*456+789"},
    ]

    response = await client.run_with_tools(
        messages, TOOLS, handle_tool,
        user_message="北京今天天气怎么样？顺便帮我算一下 123*456+789",
    )

    if response:
        print(response.content)


asyncio.run(main())
