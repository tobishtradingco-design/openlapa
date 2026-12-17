"""Writing skills: the agent teaches itself by writing into its own skill root.

`SKILLS_DIR` is read-only-ish shared material (a stock set, a platform's own). This
module owns the *writable* root — `$LAPA_USER_SKILLS_DIR`, default
`<workspace>/skills` — where the agent puts skills it wrote or installed. It loads
after the read-only roots, so a skill the agent authored overrides a stock one with
the same name.
"""

from __future__ import annotations

import re
import shutil
from dataclasses import dataclass
from pathlib import Path

NAME_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,62}$")


class SkillWriteError(Exception):
    pass


@dataclass
class Written:
    name: str
    path: Path
    created: bool


def user_skills_dir(workspace: Path, override: str | None = None) -> Path:
    path = Path(override) if override else workspace / "skills"
    path = path.expanduser()
    path.mkdir(parents=True, exist_ok=True)
    return path


def _validate_name(name: str) -> str:
    slug = name.strip().lower().replace(" ", "-")
    slug = re.sub(r"[^a-z0-9._-]+", "-", slug).strip("-")
    if not slug or not NAME_RE.match(slug):
        raise SkillWriteError(
            f"bad skill name {name!r}: use lowercase letters, digits, dot, dash, underscore"
        )
    return slug


def _frontmatter(name: str, description: str, extra: dict[str, str] | None = None) -> str:
    lines = ["---", f"name: {name}", f"description: {description.strip()}"]
    for key, value in (extra or {}).items():
        lines.append(f"{key}: {value}")
    lines.append("---")
    return "\n".join(lines)


def write_skill(
    root: Path,
    name: str,
    description: str,
    body: str,
    scripts: dict[str, str] | None = None,
    overwrite: bool = False,
    extra_meta: dict[str, str] | None = None,
) -> Written:
    """Create a skill folder with a SKILL.md and optional scripts.

    `scripts` keys are relative paths inside the skill (`scripts/run.py`); values
    are file contents. Python and shell scripts are made executable.
    """
    slug = _validate_name(name)
    if not description.strip():
        raise SkillWriteError("a skill needs a description — the model only sees that until it reads the body")

    folder = root / slug
    created = not folder.exists()
    if folder.exists() and not overwrite:
        raise SkillWriteError(
            f"skill {slug!r} already exists at {folder}; pass overwrite=true to replace it"
        )
    folder.mkdir(parents=True, exist_ok=True)

    doc = _frontmatter(slug, description, extra_meta) + "\n\n" + body.strip() + "\n"
    (folder / "SKILL.md").write_text(doc, encoding="utf-8")

    for rel, content in (scripts or {}).items():
        rel = rel.replace("\\", "/").lstrip("/")
        if ".." in Path(rel).parts:
            raise SkillWriteError(f"script path escapes the skill folder: {rel}")
        target = folder / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        if rel.endswith((".py", ".sh")):
            target.chmod(0o755)

    return Written(name=slug, path=folder, created=created)


def delete_skill(root: Path, name: str) -> Path:
    slug = _validate_name(name)
    folder = root / slug
    if not folder.is_dir():
        raise SkillWriteError(f"no skill {slug!r} in {root}")
    trash = root / ".trash"
    trash.mkdir(exist_ok=True)
    dest = trash / slug
    if dest.exists():
        shutil.rmtree(dest)
    shutil.move(str(folder), str(dest))
    return dest


def list_written(root: Path) -> list[str]:
    if not root.is_dir():
        return []
    return sorted(p.parent.name for p in root.glob("*/SKILL.md"))


def scaffold_from_repo(
    root: Path,
    repo: Path,
    name: str,
    description: str,
    body: str,
    copy_files: list[str] | None = None,
) -> Written:
    """Create a skill that keeps a few real files from a reference repo next to it.

    A study skill often needs one script worth keeping. `copy_files` are paths
    relative to the repo; they land under `<skill>/ref/` unchanged.
    """
    written = write_skill(root, name, description, body, overwrite=True)
    if copy_files:
        ref = written.path / "ref"
        ref.mkdir(exist_ok=True)
        for rel in copy_files:
            src = (repo / rel).resolve()
            try:
                src.relative_to(repo.resolve())
            except ValueError:
                raise SkillWriteError(f"path escapes the repo: {rel}")
            if not src.is_file():
                raise SkillWriteError(f"no such file in {repo.name}: {rel}")
            dest = ref / src.name
            shutil.copy2(src, dest)
    return written
