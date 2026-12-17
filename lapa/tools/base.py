"""Tool base: a decorator, a registry, and the context a tool runs in."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

REGISTRY: dict[str, "Tool"] = {}


class ToolError(Exception):
    """A tool failed in a way the model should read and react to."""


@dataclass
class ToolContext:
    workspace: Path
    session_id: str = "default"
    channel: str = "cli"
    allow_outside: bool = False
    confirm: Callable[[str], bool] | None = None
    log: Callable[[str], None] | None = None
    skills: list[Any] = field(default_factory=list)

    def resolve(self, path: str | Path, allow_skills: bool = True) -> Path:
        """Resolve a path, jailing it to the workspace (+ skill dirs) unless allow_outside."""
        raw = Path(str(path)).expanduser()
        candidate = raw if raw.is_absolute() else self.workspace / raw
        resolved = Path(candidate).resolve()
        if self.allow_outside:
            return resolved
        roots = [Path(self.workspace).resolve()]
        if allow_skills:
            roots += [Path(s.dir).resolve() for s in self.skills]
        for root in roots:
            try:
                resolved.relative_to(root)
                return resolved
            except ValueError:
                continue
        raise ToolError(
            f"path {path!r} is outside the workspace ({roots[0]}); "
            "file tools are jailed there. Use a relative path."
        )

    def relative(self, path: Path) -> str:
        try:
            return str(Path(path).resolve().relative_to(Path(self.workspace).resolve()))
        except ValueError:
            return str(path)


@dataclass
class Tool:
    name: str
    description: str
    parameters: dict[str, Any]
    handler: Callable[..., Any]
    warn: bool = False

    def schema(self) -> dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }


def tool(
    name: str | None = None,
    description: str = "",
    parameters: dict[str, Any] | None = None,
    warn: bool = False,
):
    """Register a tool. Usage:

        @tool(description="…", parameters={"type": "object", "properties": {…}})
        def my_tool(args, ctx):
            ...
    """

    def decorate(func: Callable[..., Any]) -> Callable[..., Any]:
        tool_name = name or func.__name__
        REGISTRY[tool_name] = Tool(
            name=tool_name,
            description=description or (func.__doc__ or "").strip().split("\n")[0],
            parameters=parameters or {"type": "object", "properties": {}},
            handler=func,
            warn=warn,
        )
        return func

    return decorate


def all_tools() -> list[Tool]:
    return list(REGISTRY.values())


def get_tool(name: str) -> Tool | None:
    return REGISTRY.get(name)


def openai_schema() -> list[dict[str, Any]]:
    return [t.schema() for t in REGISTRY.values()]
