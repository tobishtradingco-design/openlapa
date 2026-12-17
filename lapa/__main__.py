"""CLI entrypoint: `python -m lapa [chat|serve|telegram]`."""

from __future__ import annotations

import argparse
import sys

from .agent import Agent
from .config import Config


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="lapa", description="A small self-hosted personal assistant.")
    parser.add_argument(
        "command",
        nargs="?",
        default="chat",
        choices=["chat", "serve", "telegram", "prompt", "skills"],
        help="what to run",
    )
    parser.add_argument("--session", default=None, help="session id (default: per channel)")
    parser.add_argument("--env", default=".env", help="path to .env ('' to skip)")
    args = parser.parse_args(argv)

    config = Config.load(args.env or None)

    if args.command == "skills":
        agent = Agent(config)
        from .skills import catalog

        print(catalog(agent.skills))
        return 0

    if not config.api_key:
        print(
            "LAPA_API_KEY is not set. Copy .env.example to .env and fill it in "
            "(any OpenAI-compatible provider).",
            file=sys.stderr,
        )
        if args.command in {"chat", "serve", "telegram"}:
            return 2

    agent = Agent(config)

    if args.command == "prompt":
        print(agent.system_prompt())
        return 0

    if args.command == "chat":
        from .channels.cli import chat

        chat(agent, session_id=args.session or "cli")
        return 0

    if args.command == "serve":
        import uvicorn

        from .channels.web import build_app

        app = build_app(agent, web_token=config.web_token, base_path=config.base_path)
        uvicorn.run(app, host=config.host, port=config.port, log_level="info")
        return 0

    if args.command == "telegram":
        if not config.telegram_token:
            print("LAPA_TELEGRAM_TOKEN is not set.", file=sys.stderr)
            return 2
        from .channels.telegram import Telegram

        Telegram(agent, config.telegram_token, config.telegram_allow).run()
        return 0

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
