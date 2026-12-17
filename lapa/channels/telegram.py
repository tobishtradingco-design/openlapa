"""Telegram channel: raw Bot API over httpx, long polling. No extra dependency."""

from __future__ import annotations

import time
from typing import Any

import httpx

from ..agent import Agent

API = "https://api.telegram.org/bot{token}/{method}"
MAX_LEN = 4000


class Telegram:
    def __init__(self, agent: Agent, token: str, allow: list[str] | None = None) -> None:
        self.agent = agent
        self.token = token
        self.allow = set(allow or [])
        self.client = httpx.Client(timeout=70)
        self.pending_confirm: dict[str, str] = {}  # chat_id -> command awaiting yes/no

    # -- api ---------------------------------------------------------------

    def _call(self, method: str, **kwargs: Any) -> dict[str, Any]:
        resp = self.client.post(API.format(token=self.token, method=method), json=kwargs)
        return resp.json()

    def send(self, chat_id: int | str, text: str) -> None:
        for start in range(0, len(text), MAX_LEN):
            self._call(
                "sendMessage",
                chat_id=chat_id,
                text=text[start : start + MAX_LEN],
                disable_web_page_preview=True,
            )

    # -- run ---------------------------------------------------------------

    def run(self) -> None:
        me = self._call("getMe")
        if not me.get("ok"):
            raise SystemExit(f"Telegram rejected the token: {me.get('description')}")
        username = me["result"].get("username")
        print(f"telegram: @{username} polling (allowed users: {len(self.allow) or 'none'})")
        offset = 0
        while True:
            try:
                data = self._call(
                    "getUpdates", offset=offset, timeout=50, allowed_updates=["message"]
                )
            except httpx.HTTPError as exc:
                print(f"telegram poll failed: {exc}")
                time.sleep(3)
                continue
            for update in data.get("result", []):
                offset = update["update_id"] + 1
                message = update.get("message") or {}
                self._handle(message)

    def _handle(self, message: dict[str, Any]) -> None:
        chat = message.get("chat") or {}
        chat_id = chat.get("id")
        sender = (message.get("from") or {}).get("id")
        text = (message.get("text") or "").strip()
        if not chat_id or not text:
            return

        if self.allow and str(sender) not in self.allow and str(chat_id) not in self.allow:
            self.send(chat_id, "This bot is private.")
            return

        # a yes/no for a shell command
        if str(chat_id) in self.pending_confirm:
            command = self.pending_confirm.pop(str(chat_id))
            if text.lower() in {"y", "yes", "да"}:
                self.send(chat_id, "Running it.")
                self._turn(chat_id, f"Confirmed — run this command now: {command}")
            else:
                self.send(chat_id, "Cancelled.")
            return

        if text == "/start":
            self.send(chat_id, "Hello. Say what you need.")
            return
        if text == "/reset":
            self.agent.reset(f"tg:{chat_id}")
            self.send(chat_id, "Session cleared.")
            return
        self._turn(chat_id, text)

    def _turn(self, chat_id: int | str, text: str) -> None:
        def confirm(command: str) -> bool:
            self.pending_confirm[str(chat_id)] = command
            self.send(chat_id, f"About to run:\n{command}\n\nReply yes or no.")
            return False

        self._call("sendChatAction", chat_id=chat_id, action="typing")
        turn = self.agent.run(f"tg:{chat_id}", text, channel="telegram", confirm=confirm)
        self.send(chat_id, turn.text)
