"""Web chat: FastAPI + one server-rendered page + a JSON endpoint."""

from __future__ import annotations

import secrets
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.requests import Request

from ..agent import Agent

HERE = Path(__file__).parent
TEMPLATES = Jinja2Templates(directory=str(HERE / "templates"))


def _brand(agent: Agent, base: str) -> dict[str, str]:
    cfg = agent.config
    name = cfg.brand_name
    # split the wordmark so the tail can carry the brand colour
    cut = max(len(name) - 2, 1) if len(name) > 3 else 0
    return {
        "name": name,
        "tagline": cfg.brand_tagline,
        "glyph": cfg.brand_glyph,
        "accent": cfg.brand_accent,
        "accent_soft": cfg.brand_accent_soft,
        "headline_left": name[:cut],
        "headline_right": name[cut:],
    }


def build_app(agent: Agent, web_token: str = "", base_path: str = "/") -> FastAPI:
    app = FastAPI(title=agent.config.brand_name, docs_url=None, redoc_url=None)
    session_id = f"web:{secrets.token_hex(4)}"

    base = base_path if base_path.endswith("/") else base_path + "/"
    if base == "/":
        base = "/"

    static_dir = HERE / "templates" / "static"
    if static_dir.is_dir():
        app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

    def check(token: str | None) -> None:
        if web_token and token != web_token:
            raise HTTPException(status_code=401, detail="bad token")

    @app.get("/", response_class=HTMLResponse)
    def index(request: Request) -> HTMLResponse:
        return TEMPLATES.TemplateResponse(
            request,
            "chat.html",
            {
                "model": agent.config.model,
                "needs_token": bool(web_token),
                "brand": _brand(agent, base),
                "base": base,
            },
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
        return {"ok": True, "model": agent.config.model, "brand": agent.config.brand_name}

    return app
