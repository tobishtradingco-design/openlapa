"""Memory in plain files.

Nothing clever: markdown files in the workspace, read into the system prompt and
appended to as the day goes on. `memory/YYYY-MM-DD.md` is the raw log, `MEMORY.md`
is the distilled version.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

CORE_FILES = ("SOUL.md", "IDENTITY.md", "USER.md", "AGENTS.md")
MAX_CHARS_PER_FILE = 12_000
MAX_DAILY_LOOKBACK = 2


def read_core(workspace: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    for name in CORE_FILES:
        path = workspace / name
        if path.is_file():
            text = path.read_text(encoding="utf-8", errors="replace").strip()
            if text:
                out[name] = text[:MAX_CHARS_PER_FILE]
    return out


def read_longterm(workspace: Path) -> str:
    path = workspace / "MEMORY.md"
    if not path.is_file():
        return ""
    return path.read_text(encoding="utf-8", errors="replace").strip()[:MAX_CHARS_PER_FILE]


def recent_daily(workspace: Path, lookback: int = MAX_DAILY_LOOKBACK) -> list[tuple[str, str]]:
    """The last N daily log files, newest last."""
    folder = workspace / "memory"
    if not folder.is_dir():
        return []
    files = sorted(folder.glob("*.md"))[-lookback:]
    out: list[tuple[str, str]] = []
    for path in files:
        text = path.read_text(encoding="utf-8", errors="replace").strip()
        if text:
            out.append((path.stem, text[:MAX_CHARS_PER_FILE]))
    return out


def today_path(workspace: Path) -> Path:
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    return workspace / "memory" / f"{stamp}.md"


def append_daily(workspace: Path, note: str) -> Path:
    path = today_path(workspace)
    path.parent.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%H:%M")
    with path.open("a", encoding="utf-8") as fh:
        if path.stat().st_size == 0:
            fh.write(f"# {path.stem}\n\n")
        fh.write(f"- **{stamp}** {note.strip()}\n")
    return path


def append_longterm(workspace: Path, note: str) -> Path:
    path = workspace / "MEMORY.md"
    if not path.exists():
        path.write_text("# MEMORY.md — Long-Term Memory\n\n", encoding="utf-8")
    with path.open("a", encoding="utf-8") as fh:
        fh.write(f"- {note.strip()}\n")
    return path


def replace_section(workspace: Path, heading: str, body: str) -> Path:
    """Replace (or add) a `## heading` section in MEMORY.md, leave the rest alone."""
    path = workspace / "MEMORY.md"
    text = path.read_text(encoding="utf-8") if path.is_file() else "# MEMORY.md — Long-Term Memory\n\n"
    marker = f"## {heading.strip()}"
    lines = text.splitlines()
    start = next((i for i, line in enumerate(lines) if line.strip() == marker), None)
    new_block = [marker, "", body.strip(), ""]
    if start is None:
        text = text.rstrip() + "\n\n" + "\n".join(new_block)
    else:
        end = next(
            (i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")),
            len(lines),
        )
        text = "\n".join(lines[:start] + new_block + lines[end:])
    path.write_text(text.strip() + "\n", encoding="utf-8")
    return path
