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
    """Discover greenfield: `skills_dir` may be one directory or several
    separated by `:` (a list of Paths is fine too). Later roots win on name clash."""
    roots: list[Path] = []
    if isinstance(skills_dir, (list, tuple)):
        roots = [Path(p) for p in skills_dir]
    else:
        raw = str(skills_dir)
        roots = [Path(p) for p in raw.split(":") if p.strip()]

    found: list[Skill] = []
    seen: dict[str, int] = {}
    for root in roots:
        if not root.is_dir():
            continue
        for path in sorted(root.glob("*/SKILL.md")):
            try:
                text = path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            meta, body = _parse_frontmatter(text)
            name = meta.get("name") or path.parent.name
            skill = Skill(
                name=name,
                description=meta.get("description", "").strip(),
                body=body.strip(),
                path=path,
            )
            if name in seen:
                found[seen[name]] = skill  # later root overrides
            else:
                seen[name] = len(found)
                found.append(skill)
    return found


def catalog(skills: list[Skill], max_desc: int = 110) -> str:
    if not skills:
        return "(no skills installed)"
    lines = []
    for s in skills:
        desc = " ".join(s.description.split())
        if len(desc) > max_desc:
            desc = desc[: max_desc - 1].rstrip(" ,;.") + "…"
        lines.append(f"- {s.name}: {desc}" if desc else f"- {s.name}")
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
