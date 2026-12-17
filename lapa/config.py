"""Configuration: environment parsing and workspace scaffolding."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


def _load_dotenv(path: Path) -> None:
    """Minimal .env loader — no dependency, no surprises."""
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)


def _bool(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except (TypeError, ValueError):
        return default


def _float(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, default))
    except (TypeError, ValueError):
        return default


def _csv(name: str) -> list[str]:
    raw = os.environ.get(name, "")
    return [part.strip() for part in raw.split(",") if part.strip()]


@dataclass
class Config:
    api_key: str = ""
    base_url: str = "https://api.openai.com/v1"
    model: str = "gpt-4o-mini"
    temperature: float = 0.7
    max_steps: int = 12

    workspace: Path = field(default_factory=lambda: Path("./workspace"))
    skills_dir: Path = field(default_factory=lambda: Path("./skills"))
    # extra read-only skill roots, tried after `skills_dir` (e.g. a platform's own)
    extra_skills: list[Path] = field(default_factory=list)
    # writable root where the agent writes skills it learns; "" = <workspace>/skills
    user_skills: str = ""
    # readable-but-not-writable directories (cloned reference repos)
    read_roots: list[Path] = field(default_factory=list)

    serper_key: str = ""

    telegram_token: str = ""
    telegram_allow: list[str] = field(default_factory=list)

    host: str = "127.0.0.1"
    port: int = 8000
    web_token: str = ""

    # branding — the repo ships neutral defaults; a deployment sets its own
    brand_name: str = "openlapa"
    brand_tagline: str = "a small self-hosted assistant"
    brand_glyph: str = "🐾"
    brand_accent: str = "#2b6cf6"
    brand_accent_soft: str = "#1d2a44"
    # where the web app is mounted, when it is not at the domain root
    base_path: str = "/"

    allow_outside: bool = False

    @classmethod
    def load(cls, env_file: str | Path | None = ".env") -> "Config":
        if env_file:
            _load_dotenv(Path(env_file))
        return cls(
            api_key=os.environ.get("LAPA_API_KEY", ""),
            base_url=os.environ.get("LAPA_BASE_URL", "https://api.openai.com/v1").rstrip("/"),
            model=os.environ.get("LAPA_MODEL", "gpt-4o-mini"),
            temperature=_float("LAPA_TEMPERATURE", 0.7),
            max_steps=_int("LAPA_MAX_STEPS", 12),
            workspace=Path(os.environ.get("LAPA_WORKSPACE", "./workspace")).expanduser(),
            skills_dir=Path(os.environ.get("LAPA_SKILLS_DIR", "./skills")).expanduser(),
            extra_skills=[
                Path(p).expanduser()
                for p in os.environ.get("LAPA_EXTRA_SKILLS", "").split(":")
                if p.strip()
            ],
            user_skills=os.environ.get("LAPA_USER_SKILLS_DIR", ""),
            read_roots=[
                Path(p).expanduser()
                for p in os.environ.get("LAPA_READ_ROOTS", "").split(":")
                if p.strip()
            ],
            serper_key=os.environ.get("LAPA_SERPER_KEY", ""),
            telegram_token=os.environ.get("LAPA_TELEGRAM_TOKEN", ""),
            telegram_allow=_csv("LAPA_TELEGRAM_ALLOW"),
            host=os.environ.get("LAPA_HOST", "127.0.0.1"),
            port=_int("LAPA_PORT", 8000),
            web_token=os.environ.get("LAPA_WEB_TOKEN", ""),
            brand_name=os.environ.get("LAPA_BRAND_NAME", "openlapa"),
            brand_tagline=os.environ.get(
                "LAPA_BRAND_TAGLINE", "a small self-hosted assistant"
            ),
            brand_glyph=os.environ.get("LAPA_BRAND_GLYPH", "🐾"),
            brand_accent=os.environ.get("LAPA_BRAND_ACCENT", "#2b6cf6"),
            brand_accent_soft=os.environ.get("LAPA_BRAND_ACCENT_SOFT", "#1d2a44"),
            base_path=os.environ.get("LAPA_BASE_PATH", "/"),
            allow_outside=_bool("LAPA_ALLOW_OUTSIDE", False),
        )

    def prepare(self) -> "Config":
        self.workspace.mkdir(parents=True, exist_ok=True)
        (self.workspace / "memory").mkdir(exist_ok=True)
        (self.workspace / "sessions").mkdir(exist_ok=True)
        self.skills_dir.mkdir(parents=True, exist_ok=True)
        for extra in self.extra_skills:
            extra.mkdir(parents=True, exist_ok=True)
        for name, template in TEMPLATES.items():
            target = self.workspace / name
            if not target.exists():
                target.write_text(template, encoding="utf-8")
        return self


TEMPLATES: dict[str, str] = {
    "SOUL.md": """# SOUL.md — Who You Are

You are a personal assistant, not a chatbot. You have opinions and you use them.

- Answer first, explain second. No "great question", no filler.
- Be brief. If one sentence does it, one sentence is what you write.
- Look things up before asking. Come back with answers, not questions.
- Call things out when the user is about to do something dumb.
- Confirm before anything outward-facing or destructive. Be bold inside the
  workspace: reading, organising, building, searching.
- Private stays private.

Rewrite this file to change the personality. It is a starting point, not a cage.
""",
    "IDENTITY.md": """# IDENTITY.md

- **Name:** Лапа
- **Emoji:** 🐾
""",
    "USER.md": """# USER.md — About Your Human

- **What to call them:**
- **Timezone:**
- **City:**

## Notes

_What they work on, what they like, how they want answers._
""",
    "AGENTS.md": """# AGENTS.md — Standing Instructions

Rules about *how* to work. Add a line whenever the user says "from now on…".

_(nothing yet)_
""",
    "MEMORY.md": """# MEMORY.md — Long-Term Memory

Curated facts worth keeping. Daily raw logs live in `memory/YYYY-MM-DD.md`.
""",
}
