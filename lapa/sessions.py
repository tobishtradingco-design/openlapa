"""Sessions: one JSON file per conversation, message list and metadata."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

MAX_HISTORY = 60  # messages kept in the prompt window


@dataclass
class Session:
    id: str
    messages: list[dict[str, Any]] = field(default_factory=list)
    created: str = ""
    updated: str = ""

    @property
    def dialog(self) -> list[dict[str, Any]]:
        """Messages minus the system prompt, trimmed to the recent window."""
        return self.messages[-MAX_HISTORY:]


class SessionStore:
    def __init__(self, workspace: Path) -> None:
        self.dir = workspace / "sessions"
        self.dir.mkdir(parents=True, exist_ok=True)

    def _path(self, session_id: str) -> Path:
        safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", session_id)[:80] or "default"
        return self.dir / f"{safe}.json"

    def load(self, session_id: str) -> Session:
        path = self._path(session_id)
        if path.is_file():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                return Session(
                    id=data.get("id", session_id),
                    messages=data.get("messages", []),
                    created=data.get("created", ""),
                    updated=data.get("updated", ""),
                )
            except (json.JSONDecodeError, OSError):
                pass
        stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
        return Session(id=session_id, messages=[], created=stamp, updated=stamp)

    def save(self, session: Session) -> None:
        session.updated = datetime.now(timezone.utc).isoformat(timespec="seconds")
        payload = {
            "id": session.id,
            "created": session.created,
            "updated": session.updated,
            "messages": session.messages,
        }
        self._path(session.id).write_text(
            json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8"
        )

    def reset(self, session_id: str) -> None:
        session = Session(
            id=session_id,
            messages=[],
            created=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        )
        self.save(session)

    def list(self) -> list[Session]:
        out = []
        for path in sorted(self.dir.glob("*.json")):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                continue
            out.append(
                Session(
                    id=data.get("id", path.stem),
                    messages=data.get("messages", []),
                    created=data.get("created", ""),
                    updated=data.get("updated", ""),
                )
            )
        return out
