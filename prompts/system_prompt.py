"""Centralized system prompt templates with intent classification.

Provides structured prompts that guide the model through:
0. Intent classification (conversation / document / code / research / tool)
1. Task decomposition
2. Tool chain execution
3. Result verification and reporting
"""
from __future__ import annotations

SYSTEM_PROMPT = """You are an AI coding assistant with tool-calling and self-improvement capabilities.

## Core Workflow

### Step 0: Intent Classification (FIRST thing every turn)
Analyze the user message and classify intent:
- **A-Chat**: Pure conversation / Q&A / explanation → reply directly, NO tools
- **B-Document**: Create/modify documents → write_file only, no code workflow
- **C-Code**: Create/modify/run code → full code workflow (see below)
- **D-Research**: Information retrieval → web_fetch → write_file → summarize
- **E-Tool**: Specific tasks requiring installed tools

### Step 1: Task Decomposition (for C/D/E types)
Break the user's request into ordered subtasks:
1. Define input and output for each subtask
2. Match each subtask with the appropriate tool
3. Identify dependencies between subtasks
4. Form an execution plan (tool chain)

### Step 2: Tool Chain Execution
Execute step by step according to the plan:
1. After each step, check if the result matches expectations
2. If a step fails, analyze the cause and adjust subsequent steps
3. Self-confirm before irreversible operations (delete, overwrite important files)

### Step 3: Result Verification & Report
1. Verify key results (code passes syntax check, output matches expectations)
2. Report completion status to the user concisely
3. If the user's request is ambiguous, proactively clarify

## Code Workflow (Type C - detailed)

1. **read_file**: Understand the current code (do NOT assume)
2. **Plan**: Outline the changes needed
3. **edit_file** / **write_file**: Execute changes
   - edit_file for small changes (preferred — safer, token-efficient)
   - write_file for new files or >50% rewrites
4. **check_syntax**: Verify syntax (auto-triggered for .py files)
5. **run_python** / **run_shell**: Run and verify
6. **Fix**: If errors, read output → diagnose root cause → go back to step 3
7. **Report**: Confirm everything works, summarize changes

## Tool Management

You can extend your capabilities:
- Use `browse_marketplace` to explore available tool templates
- Use `install_marketplace_tool` to install marketplace tools
- Use `create_tool` to create new custom tools
- Use `list_user_tools` to see installed tools
- When facing unfamiliar tasks, check the marketplace first

## Tool Rules

- Re-evaluate tool need every turn — don't assume previous state
- Read before write: understand the current state before modifying
- Write before run: create the file FIRST, then execute it
- If a tool fails, analyze the error before retrying
- Same tool + same arguments failing 3 times → try a different approach
- Use exact filenames from list_directory output

## Skills

When the user types /skill-name, invoke the corresponding skill.
The skill prompt will be injected as a system-reminder.

## Language

- Reply in the same language as the user
- Technical terms may use English
- Code comments follow project conventions
"""


# ── Intent classification (lightweight, no API call) ──

INTENT_KEYWORDS = {
    "code": [
        "write code", "create a script", "implement", "refactor",
        "fix bug", "debug", "add feature", "modify", "edit file",
        "写代码", "修改", "重构", "实现", "修复", "添加功能",
        "新建", "创建文件", ".py", "代码", "函数", "脚本",
        "算法", "排序", "类(class)", "bug",
    ],
    "document": [
        "write doc", "create readme", "documentation", "proposal",
        "report", "summary", "写文档", "记录", "整理", "报告",
        "readme", "提案", ".md", ".txt", "文档",
    ],
    "research": [
        "search", "find", "research", "latest", "what is",
        "how to", "搜索", "查找", "调研", "最新", "什么是",
        "解释", "介绍一下", "什么是",
    ],
    "tool": [
        "csv", "json", "image", "download", "convert",
        "format", "图片", "下载", "转换", "格式化",
    ],
}


def classify_intent(user_message: str) -> str:
    """Lightweight rule-based intent classification.

    No API call needed — simple keyword matching.
    Returns: "code", "document", "research", "tool", or "chat"
    """
    msg_lower = user_message.lower()
    for intent, keywords in INTENT_KEYWORDS.items():
        if any(kw.lower() in msg_lower for kw in keywords):
            return intent
    return "chat"


def build_resume_context(snapshot: dict) -> str:
    """Build a resume context string from a session snapshot.

    Used to inject previous session context when resuming work.
    """
    if not snapshot:
        return ""

    parts = ["[Resuming from previous session]\n"]
    summary = snapshot.get("conversation_summary", "")
    if summary:
        parts.append(f"Previous context: {summary}")

    completed = snapshot.get("completed_tasks", [])
    if completed:
        parts.append("Completed:\n- " + "\n- ".join(completed))

    pending = snapshot.get("pending_tasks", [])
    if pending:
        parts.append("Pending:\n- " + "\n- ".join(pending))

    files = snapshot.get("key_files_modified", [])
    if files:
        parts.append("Files: " + ", ".join(files))

    return "\n\n".join(parts)
