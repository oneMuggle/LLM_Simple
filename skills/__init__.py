from __future__ import annotations
"""Skill system — reusable prompt templates with YAML frontmatter.

Skills are loaded from multiple sources (priority: later overrides earlier):
1. builtin/       — shipped with the app
2. skills/user/    — user-level (project-local)
3. .claude/skills/        — project-level

Format: skills/<name>/SKILL.md with YAML frontmatter + markdown body.

Usage:
    from skills import SkillLoader

    loader = SkillLoader()
    loader.load_all()

    # Invoke a skill
    prompt = loader.invoke("code-review", file="src/app.py")
"""

from skills.loader import SkillLoader
from skills.tool import SkillTool, inject_skill_prompt
