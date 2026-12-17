"""Terminal chat."""

from __future__ import annotations

import sys

from ..agent import Agent, Step

DIM = "\033[2m"
BOLD = "\033[1m"
CYAN = "\033[36m"
YELLOW = "\033[33m"
RESET = "\033[0m"


def _confirm(command: str) -> bool:
    print(f"\n{YELLOW}about to run:{RESET} {command}")
    answer = input("run it? [y/N] ").strip().lower()
    return answer in {"y", "yes"}


def chat(agent: Agent, session_id: str = "cli") -> None:
    print(f"{BOLD}openlapa{RESET} — model {agent.config.model}")
    print(f"{DIM}workspace {agent.config.workspace} · /help for commands · Ctrl-D to quit{RESET}\n")

    while True:
        try:
            line = input(f"{CYAN}you ›{RESET} ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return
        if not line:
            continue
        if line in {"/quit", "/exit"}:
            return
        if line == "/reset":
            agent.reset(session_id)
            print(f"{DIM}session cleared{RESET}\n")
            continue
        if line == "/memory":
            print(agent.system_prompt())
            continue
        if line == "/help":
            print(f"{DIM}/reset clear the session · /memory show the prompt · /quit leave{RESET}\n")
            continue

        def show(step: Step) -> None:
            mark = "!" if step.error else "·"
            preview = step.result.replace("\n", " ")[:110]
            print(f"{DIM}  {mark} {step.name} → {preview}{RESET}")

        turn = agent.run(session_id, line, channel="cli", confirm=_confirm, on_step=show)
        print(f"\n{BOLD}lapa ›{RESET} {turn.text}\n")
