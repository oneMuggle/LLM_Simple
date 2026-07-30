"""SkillTool — invoke a skill and inject its prompt into the conversation.

Mimics CC-HH's SkillTool: validates the skill exists, builds the prompt
with $arg substitution, and injects it as a context message.

Usage:
    from skills import SkillLoader, SkillTool

    loader = SkillLoader()
    loader.load_all()

    tool = SkillTool(loader)
    messages = tool.invoke("code-review", {"file": "src/app.py"}, messages)
"""
from __future__ import annotations

import logging
from typing import Any

from skills.loader import Skill, SkillLoader

log = logging.getLogger(__name__)


class SkillTool:
    """Tool for invoking skills by name."""

    def __init__(self, loader: SkillLoader):
        self.loader = loader

    @property
    def definition(self) -> dict[str, Any]:
        """OpenAI function-calling tool definition.

        Add this to your tools list to let the model invoke skills.
        """
        skills_list = self.loader.list_visible()
        skill_names = [s.name for s in skills_list]
        descriptions = "\n".join(
            f"- {s.name}: {s.description}"
            for s in skills_list
        ) or "(no skills available)"

        skill_prop: dict = {
            "type": "string",
            "description": f"Skill name. One of: {', '.join(skill_names)}",
        }
        if skill_names:
            skill_prop["enum"] = skill_names

        return {
            "type": "function",
            "function": {
                "name": "invoke_skill",
                "description": (
                    f"Invoke a skill to get specialized guidance. "
                    f"Available skills:\n{descriptions}"
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "skill": skill_prop,
                        "args": {
                            "type": "object",
                            "description": "Optional arguments for the skill",
                        },
                    },
                    "required": ["skill"],
                },
            },
        }

    def invoke(self, skill_name: str, args: dict[str, Any] | None = None,
               messages: list[dict[str, Any]] | None = None
               ) -> tuple[str, list[dict[str, Any]]]:
        """Invoke a skill by name.

        Args:
            skill_name: Name of the skill to invoke.
            args: Optional argument dict for $arg substitution.
            messages: Existing messages list (skill prompt is appended).

        Returns:
            (status_message, updated_messages)
        """
        skill = self.loader.get(skill_name)
        if not skill:
            msg = f"Unknown skill: {skill_name}"
            log.warning(msg)
            return msg, messages or []

        prompt = skill.invoke_prompt(args or {})

        # Build the injection message
        injection = {
            "role": "user",
            "content": (
                f"<system-reminder>\n"
                f"Skill '{skill.name}' loaded: {skill.description}\n"
                f"When to use: {skill.when_to_use}\n"
                f"</system-reminder>\n\n"
                f"{prompt}"
            ),
        }

        updated = list(messages or [])
        # Insert before the last user message if there is one
        if updated and updated[-1].get("role") == "user":
            updated.insert(-1, injection)
        else:
            updated.append(injection)

        log.info("Skill invoked: %s (source=%s, context=%s)",
                 skill.name, skill.source, skill.context)
        return f"Skill '{skill_name}' loaded.", updated


def inject_skill_prompt(skill: Skill, args: dict[str, str] | None = None
                        ) -> dict[str, Any]:
    """Build a standalone injection message for a skill.

    Use this when you want to inject a skill without the full SkillTool.
    """
    prompt = skill.invoke_prompt(args or {})
    return {
        "role": "user",
        "content": (
            f"<system-reminder>\n"
            f"Skill '{skill.name}' loaded: {skill.description}\n"
            f"When to use: {skill.when_to_use}\n"
            f"</system-reminder>\n\n"
            f"{prompt}"
        ),
    }
