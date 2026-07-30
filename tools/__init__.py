from __future__ import annotations
"""Built-in tools for file, shell, and web operations.

Each tool provides:
- definition: OpenAI function-calling tool schema
- execute(args) -> str: synchronous tool execution

Usage:
    from tools import get_all_tools, execute_tool, register_tool

    tools = get_all_tools(workspace=".")
    result = execute_tool("read_file", {"file_path": "README.md"})

    # Register a user tool
    register_tool(my_definition, my_executor)
"""

from tools.registry import (
    get_all_tools,
    get_builtin_tools,
    get_user_tools,
    execute_tool,
    get_tool_handler,
    register_tool,
    unregister_tool,
    list_tool_names,
)
