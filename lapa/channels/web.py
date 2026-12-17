"""Web chat: FastAPI + one server-rendered page + a JSON endpoint."""

from __future__ import annotations

import secrets
from pathlib import Path

from fastapi import FastAPI, Form, Header, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.templating import Jinja2Templates
from starlette.requests import Request

from ..agent import Agent

TEMPLATES = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))


def build_app(agent: Agent, web_token: str = "") -> FastAPI:
    app = FastAPI(title="openlapa", docs_url=None, redoc_url=None)
    session_id = f"web:{secrets.token_hex(4)}"

    def check(token: str | None) -> None:
        if web_token and token != web_token:
            raise HTTPException(status_code=401, detail="bad token")

    @app.get("/", response_class=HTMLResponse)
    def index(request: Request) -> HTMLResponse:
        return TEMPLATES.TemplateResponse(
            request,
            "chat.html",
            {"model": agent.config.model, "needs_token": bool(web_token)},
        )

    @app.post("/api/chat")
    def chat(payload: dict, x_lapa_token: str | None = Header(default=None)) -> JSONResponse:
        check(x_lapa_token)
        text = (payload.get("message") or "").strip()
        if not text:
            raise HTTPException(status_code=400, detail="empty message")
        sid = payload.get("session") or session_id
        turn = agent.run(sid, text, channel="web")
        return JSONResponse(
            {
                "text": turn.text,
                "steps": [
                    {"name": s.name, "result": s.result[:400], "error": s.error}
                    for s in turn.steps
                ],
            }
        )

    @app.post("/api/reset")
    def reset(payload: dict | None = None, x_lapa_token: str | None = Header(default=None)):
        check(x_lapa_token)
        sid = (payload or {}).get("session") or session_id
        agent.reset(sid)
        return {"ok": True}

    @app.get("/healthz")
    def healthz() -> dict:
        return {"ok": True, "model": agent.config.model}

    return app
