"""Tool registry and the tools that ship with the assistant."""

from .base import (
    Tool,
    ToolContext,
    ToolError,
    all_tools,
    get_tool,
    openai_schema,
    tool,
)
from . import builtin  # noqa: F401  (registers the built-ins on import)

__all__ = [
    "Tool",
    "ToolContext",
    "ToolError",
    "all_tools",
    "get_tool",
    "openai_schema",
    "tool",
]
