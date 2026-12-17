"""Skills: folders with a SKILL.md, loaded on demand.

Frontmatter is a tiny YAML subset — `name`, `description`, flat keys only. No
dependency, no YAML parser to get wrong.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

FRONTMATTER = re.compile(r"^---\s*\n(.*?)\n---\s*\n?", re.S)


@dataclass
class Skill:
    name: str
    description: str
    body: str
    path: Path

    @property
    def dir(self) -> Path:
        return self.path.parent


def _parse_frontmatter(text: str) -> tuple[dict[str, str], str]:
    match = FRONTMATTER.match(text)
    if not match:
        return {}, text
    meta: dict[str, str] = {}
    for line in match.group(1).splitlines():
        line = line.strip()
        if not line or line.startswith("#") or ":" not in line:
            continue
        key, _, value = line.partition(":")
        meta[key.strip()] = value.strip().strip('"').strip("'")
    return meta, text[match.end():]


def discover(skills_dir: Path) -> list[Skill]:
    if not skills_dir.is_dir():
        return []
    found: list[Skill] = []
    for path in sorted(skills_dir.glob("*/SKILL.md")):
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        meta, body = _parse_frontmatter(text)
        name = meta.get("name") or path.parent.name
        found.append(
            Skill(
                name=name,
                description=meta.get("description", "").strip(),
                body=body.strip(),
                path=path,
            )
        )
    return found


def catalog(skills: list[Skill]) -> str:
    if not skills:
        return "(no skills installed)"
    lines = [f"- {s.name}: {s.description}" if s.description else f"- {s.name}" for s in skills]
    return "\n".join(lines)


def find(skills: list[Skill], name: str) -> Skill | None:
    target = name.strip().lower()
    for skill in skills:
        if skill.name.lower() == target:
            return skill
    return None


def read_skill(skill: Skill, max_chars: int = 20_000) -> str:
    header = f"# Skill: {skill.name}\nDirectory: {skill.dir}\n\n"
    return (header + skill.body)[:max_chars]
