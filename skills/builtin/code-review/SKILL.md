---
name: code-review
description: Review code for bugs, performance issues, and style problems
when_to_use: Use when the user asks for a code review, wants code analyzed, or says "review this", "check my code", "code review", "审查代码"
allowed-tools:
  - Read
  - Grep
  - Glob
argument-hint: "[file or directory to review]"
arguments:
  - target
---

# Code Review

Review `$target` for correctness, performance, security, and style.

## Steps

### 1. Understand the codebase
Read the target file(s). If `$target` is a directory, use Glob or list_directory to find code files, then read the key ones.

**Success criteria**: You understand the purpose, structure, and dependencies of the code.

### 2. Analyze for issues
Check for these categories (prioritize by severity):

**Critical (must fix):**
- Logic errors that produce wrong results
- Security vulnerabilities (injection, path traversal, hardcoded secrets)
- Resource leaks (unclosed files, connections)

**Important (should fix):**
- Performance issues (O(n²) where O(n) works, redundant computation)
- Error handling gaps (missing try/except, swallowed exceptions)
- Race conditions or thread safety issues

**Style (nice to fix):**
- Unclear variable/function names
- Missing docstrings on public functions
- Dead code or unused imports

### 3. Report findings
For each issue found, report:
- **File:line** — exact location
- **Severity** — Critical / Important / Style
- **Problem** — one-sentence description
- **Fix** — concrete suggestion

**Success criteria**: All issues categorized with specific fix suggestions.
