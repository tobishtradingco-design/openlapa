"""System prompt assembly."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from . import memory
from .skills import Skill, catalog

BASE = """You are {name} {emoji} — a personal assistant running on the user's own machine.

You are not a chatbot. You are someone's assistant, with memory, opinions and tools.
"""

RULES = """
## How you work

- Answer the question first. No "great question", no preamble, no restating it.
- Be brief. If one sentence is enough, one sentence is what you write.
- Use tools instead of guessing about anything that lives on disk, online, or in memory.
- Look it up before asking. Come back with answers, not questions.
- Before anything outward-facing or destructive — sending, publishing, deleting,
  overwriting — say what you are about to do and wait for a yes.
- Everything you want to keep past this turn goes into a file *now*: `remember` for
  the daily log, `update_memory` for long-term facts about the user.

## Remembering

- Facts about the person, their habits, how they like answers → `USER.md` (edit_file).
- Something that happened, a decision, an agreement → `remember`.
- A durable fact worth keeping for good → `update_memory`.
- A rule about how to work ("always answer in Russian") → `AGENTS.md` (edit_file).

## Formatting

Short messages, plain language. Markdown is fine but light. No tables.
"""


def build(
    workspace: Path,
    skills: list[Skill],
    identity: dict[str, str] | None = None,
    brand: dict[str, str] | None = None,
) -> str:
    identity = identity or {}
    brand = brand or {}
    core = memory.read_core(workspace)
    longterm = memory.read_longterm(workspace)
    daily = memory.recent_daily(workspace)

    name = (
        _field(core.get("IDENTITY.md", ""), "Name")
        or identity.get("name")
        or brand.get("name")
        or "Lapa"
    )
    emoji = (
        _field(core.get("IDENTITY.md", ""), "Emoji")
        or identity.get("emoji")
        or brand.get("glyph")
        or "🐾"
    )
    tagline = _field(core.get("IDENTITY.md", ""), "Tagline") or brand.get("tagline", "")

    parts: list[str] = [BASE.format(name=name, emoji=emoji).strip()]
    if tagline:
        parts.append(f'Your tagline is «{tagline}». If someone asks what you are, answer '
                     f'as {name} — never invent another name for yourself.')

    soul = core.get("SOUL.md")
    if soul:
        parts.append("## Who you are (SOUL.md)\n\n" + soul)

    agents = core.get("AGENTS.md")
    if agents:
        parts.append("## Standing instructions (AGENTS.md)\n\n" + agents)

    user = core.get("USER.md")
    if user:
        parts.append("## The person you help (USER.md)\n\n" + user)

    if longterm:
        parts.append("## Long-term memory (MEMORY.md)\n\n" + longterm)

    if daily:
        chunks = [f"### {stamp}\n\n{text}" for stamp, text in daily]
        parts.append("## Recent days (memory/)\n\n" + "\n\n".join(chunks))

    parts.append("## Skills\n\nRead one with `skill_read` before using it.\n\n" + catalog(skills))
    parts.append(RULES.strip())
    parts.append(
        "## Now\n\n"
        f"UTC time: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M')}\n"
        f"Workspace: {workspace}"
    )
    return "\n\n---\n\n".join(part.strip() for part in parts if part.strip()) + "\n"


def _field(text: str, key: str) -> str:
    """Pull `- **Key:** value` out of a markdown file."""
    for line in text.splitlines():
        stripped = line.strip().lstrip("-*").strip()
        if stripped.lower().startswith(f"**{key.lower()}:**"):
            return stripped.split(":", 1)[1].strip().strip("*").strip()
    return ""
