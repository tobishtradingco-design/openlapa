"""The agent loop: messages → model → tools → messages, until a text answer."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from . import memory, prompts, skills as skills_mod, skillwriter, tools as tools_mod
from .config import Config
from .llm import LLM, LLMError, assistant_message, tool_result_message
from .sessions import Session, SessionStore
from .tools.base import ToolContext, ToolError


@dataclass
class Step:
    """One tool call the model made, for the UI to narrate."""

    name: str
    arguments: dict[str, Any]
    result: str
    error: bool = False


@dataclass
class Turn:
    text: str
    steps: list[Step] = field(default_factory=list)
    stopped: bool = False


class Agent:
    def __init__(self, config: Config, llm: LLM | None = None) -> None:
        self.config = config.prepare()
        self.llm = llm or LLM(
            api_key=config.api_key,
            base_url=config.base_url,
            model=config.model,
            temperature=config.temperature,
        )
        self.store = SessionStore(self.config.workspace)
        self.user_skills = skillwriter.user_skills_dir(
            self.config.workspace, self.config.user_skills or None
        )
        self.skills = skills_mod.discover(
            [self.config.skills_dir, *self.config.extra_skills, self.user_skills]
        )

    # -- prompt -----------------------------------------------------------

    def system_prompt(self) -> str:
        cfg = self.config
        return prompts.build(
            cfg.workspace,
            self.skills,
            brand={"name": cfg.brand_name, "glyph": cfg.brand_glyph, "tagline": cfg.brand_tagline},
        )

    # -- one turn ---------------------------------------------------------

    def run(
        self,
        session_id: str,
        user_text: str,
        channel: str = "cli",
        confirm: Callable[[str], bool] | None = None,
        on_step: Callable[[Step], None] | None = None,
    ) -> Turn:
        session = self.store.load(session_id)
        session.messages.append({"role": "user", "content": user_text})

        ctx = ToolContext(
            workspace=self.config.workspace,
            session_id=session_id,
            channel=channel,
            allow_outside=self.config.allow_outside,
            confirm=confirm,
            skills=self.skills,
            user_skills_dir=str(self.user_skills),
            read_roots=[str(r) for r in self.config.read_roots],
        )

        turn = Turn(text="")
        tool_schemas = tools_mod.openai_schema()

        for _ in range(self.config.max_steps):
            payload: list[dict[str, Any]] = [
                {"role": "system", "content": self.system_prompt()},
                *session.dialog,
            ]
            try:
                response = self.llm.complete(payload, tools=tool_schemas)
            except LLMError as exc:
                turn.text = f"The model call failed: {exc}"
                turn.stopped = True
                break

            if not response.has_tool_calls:
                turn.text = response.text or "(no answer)"
                session.messages.append({"role": "assistant", "content": turn.text})
                break

            session.messages.append(assistant_message(response.text, response.tool_calls))
            for call in response.tool_calls:
                result, error = self._dispatch(call.name, call.arguments, ctx)
                step = Step(name=call.name, arguments=call.arguments, result=result, error=error)
                turn.steps.append(step)
                if on_step:
                    on_step(step)
                session.messages.append(tool_result_message(call.id, result))
        else:
            turn.text = "Stopped: too many tool calls in one turn. Ask me to continue if needed."
            turn.stopped = True

        self.store.save(session)
        self.refresh_skills()
        return turn

    def refresh_skills(self) -> None:
        """Re-read skill roots — the agent may have written or installed a skill."""
        self.skills = skills_mod.discover(
            [self.config.skills_dir, *self.config.extra_skills, self.user_skills]
        )

    def _dispatch(
        self, name: str, arguments: dict[str, Any], ctx: ToolContext
    ) -> tuple[str, bool]:
        tool = tools_mod.get_tool(name)
        if not tool:
            return (f"error: no tool named {name!r}", True)
        try:
            result = tool.handler(arguments or {}, ctx)
            return (str(result)[:20_000], False)
        except ToolError as exc:
            return (f"error: {exc}", True)
        except Exception as exc:  # noqa: BLE001 — surface it to the model, not the user
            return (f"error: {type(exc).__name__}: {exc}", True)

    # -- helpers ----------------------------------------------------------

    def reset(self, session_id: str) -> None:
        self.store.reset(session_id)

    def log_note(self, note: str) -> Path:
        return memory.append_daily(self.config.workspace, note)
