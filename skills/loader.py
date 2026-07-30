"""Skill loader — multi-source SKILL.md scanner.

Loads skills from:
1. builtin/           — shipped with the app
2. skills/user/    — user-level (project-local)
3. .claude/skills/        — project-level (walk up from cwd)

Priority: project > user > builtin (later overrides earlier).
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from skills.frontmatter import parse_frontmatter

log = logging.getLogger(__name__)


@dataclass
class Skill:
    """A loaded skill from a SKILL.md file."""
    name: str
    description: str = ""
    when_to_use: str = ""
    allowed_tools: list[str] = field(default_factory=list)
    arguments: list[str] = field(default_factory=list)
    argument_hint: str = ""
    context: str = "inline"         # "inline" or "fork"
    model: str = ""                 # optional model override
    user_invocable: bool = True
    body: str = ""                  # markdown content after frontmatter
    base_dir: str = ""              # directory containing SKILL.md
    source: str = ""                # "builtin", "user", or "project"

    def invoke_prompt(self, args: dict[str, str] | str | None = None) -> str:
        """Build the prompt to inject when this skill is invoked.

        Substitutes $arg_name placeholders in the body.

        Defensive: if a string is passed (some smaller LLMs serialize
        nested objects as JSON strings), it's parsed back to a dict.
        Malformed strings fall back to an empty dict instead of raising.
        """
        # ── Normalize args to dict ──
        if args is None:
            args = {}
        elif isinstance(args, str):
            try:
                parsed = json.loads(args)
                args = parsed if isinstance(parsed, dict) else {}
            except (json.JSONDecodeError, ValueError, TypeError):
                args = {}

        body = self.body
        if args:
            for key, val in args.items():
                body = body.replace(f"${key}", str(val))

        # Prepend base directory for file references
        header = ""
        if self.base_dir:
            header = f"Base directory for this skill: {self.base_dir}\n\n"

        return header + body


class SkillLoader:
    """Load skills from multiple sources."""

    def __init__(self, cwd: str | Path = "."):
        self.cwd = Path(cwd).resolve()
        self._skills: dict[str, Skill] = {}

        # Source directories (builtin is relative to this file)
        self._builtin_dir = Path(__file__).resolve().parent / "builtin"
        self._user_dir = Path(__file__).resolve().parent / "user"
        self._project_dir_name = ".claude"  # will be skills/ inside

    # ── Public API ────────────────────────────────

    def load_all(self) -> dict[str, Skill]:
        """Load skills from all sources. Returns {name: Skill}."""
        self._skills.clear()

        # Load in priority order (later sources override earlier)
        sources: list[tuple[str, list[Skill]]] = [
            ("builtin", self._load_dir(self._builtin_dir)),
            ("user", self._load_dir(self._user_dir)),
        ]

        # Project: walk up from cwd
        for proj_dir in self._walk_project_dirs():
            skills = self._load_dir(proj_dir)
            if skills:
                sources.append(("project", skills))

        for source, skills in sources:
            for skill in skills:
                skill.source = source
                self._skills[skill.name] = skill

        log.info("Loaded %d skills from %d sources",
                 len(self._skills), len(sources))
        return self._skills

    def get(self, name: str) -> Skill | None:
        """Get a skill by name."""
        return self._skills.get(name)

    def list_all(self) -> list[Skill]:
        """List all loaded skills."""
        return sorted(self._skills.values(), key=lambda s: s.name)

    def list_visible(self) -> list[Skill]:
        """List skills the user can invoke (user_invocable + has when_to_use)."""
        return [s for s in self.list_all()
                if s.user_invocable and s.when_to_use]

    def discover_for_file(self, file_path: str | Path) -> list[Skill]:
        """Walk up from file_path to find .claude/skills/ directories.

        Called before file operations to dynamically discover project skills.
        Similar to CC-HH's discoverSkillDirsForPaths.
        """
        discovered: list[Skill] = []
        current = Path(file_path).resolve().parent
        cwd = self.cwd
        seen: set[str] = set()

        while current != cwd.parent:
            skill_dir = current / self._project_dir_name / "skills"
            key = str(skill_dir)
            if key not in seen and skill_dir.is_dir():
                seen.add(key)
                new_skills = self._load_dir(skill_dir)
                for skill in new_skills:
                    if skill.name not in self._skills:
                        skill.source = "project"
                        self._skills[skill.name] = skill
                        discovered.append(skill)
            if current == current.parent:  # reached root
                break
            current = current.parent

        if discovered:
            log.info("Dynamic discovery: %d skills from file %s",
                     len(discovered), file_path)
        return discovered

    # ── Internal ──────────────────────────────────

    def _walk_project_dirs(self) -> list[Path]:
        """Walk up from cwd to find .claude/skills/ directories."""
        dirs: list[Path] = []
        current = self.cwd
        while True:
            skill_dir = current / self._project_dir_name / "skills"
            if skill_dir.is_dir():
                dirs.append(skill_dir)
            if current == current.parent:
                break
            current = current.parent
        return dirs

    def _load_dir(self, path: Path) -> list[Skill]:
        """Load all skills from a skills directory.

        Expects: <path>/<skill-name>/SKILL.md
        """
        skills: list[Skill] = []
        if not path.is_dir():
            return skills

        try:
            for entry in sorted(path.iterdir()):
                if not entry.is_dir():
                    continue
                skill_md = entry / "SKILL.md"
                if not skill_md.is_file():
                    continue
                try:
                    skill = self._parse_skill_file(skill_md, entry)
                    if skill:
                        skills.append(skill)
                except Exception as e:
                    log.warning("Failed to parse skill %s: %s", skill_md, e)
        except PermissionError:
            log.warning("Cannot access skills dir: %s", path)

        return skills

    def _parse_skill_file(self, filepath: Path, base_dir: Path) -> Skill | None:
        """Parse a single SKILL.md file into a Skill object."""
        try:
            content = filepath.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as e:
            log.warning("Cannot read %s: %s", filepath, e)
            return None

        frontmatter, body = parse_frontmatter(content)

        name = frontmatter.get("name", base_dir.name)
        if not name:
            return None

        return Skill(
            name=str(name),
            description=str(frontmatter.get("description", "")),
            when_to_use=str(frontmatter.get("when_to_use", "")),
            allowed_tools=_parse_list(frontmatter.get("allowed-tools", [])),
            arguments=_parse_list(frontmatter.get("arguments", [])),
            argument_hint=str(frontmatter.get("argument-hint", "")),
            context=str(frontmatter.get("context", "inline")),
            model=str(frontmatter.get("model", "")),
            user_invocable=frontmatter.get("user-invocable", True) is not False,
            body=body,
            base_dir=str(base_dir),
        )


def _parse_list(value: Any) -> list[str]:
    """Normalize a value to a list of strings."""
    if isinstance(value, list):
        return [str(v) for v in value]
    if isinstance(value, str) and value:
        return [value]
    return []
