"""The built-in tools: files, shell, web, memory, skills."""

from __future__ import annotations

import html
import json
import os
import re
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

from .. import memory, skills as skills_mod
from .base import ToolContext, ToolError, tool

MAX_OUTPUT = 20_000

# --- files -----------------------------------------------------------------


@tool(
    description="Read a text file from the workspace. Returns numbered lines.",
    parameters={
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "Path relative to the workspace"},
            "offset": {"type": "integer", "description": "Start line (1-based)"},
            "limit": {"type": "integer", "description": "How many lines at most"},
        },
        "required": ["path"],
    },
)
def read_file(args: dict[str, Any], ctx: ToolContext) -> str:
    path = ctx.resolve(args["path"])
    if not path.is_file():
        raise ToolError(f"no such file: {args['path']}")
    if path.stat().st_size > 2_000_000:
        raise ToolError("file is larger than 2 MB; read a slice or use shell")
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        raise ToolError(f"could not read {args['path']}: {exc}") from exc
    lines = text.splitlines()
    offset = max(int(args.get("offset") or 1), 1)
    limit = int(args.get("limit") or 0) or 2000
    chunk = lines[offset - 1 : offset - 1 + limit]
    numbered = "\n".join(f"{offset + i:>5}  {line}" for i, line in enumerate(chunk))
    tail = "" if offset - 1 + limit >= len(lines) else f"\n… ({len(lines)} lines total)"
    return (numbered + tail)[:MAX_OUTPUT] or "(empty file)"


@tool(
    description="Create or overwrite a file with the given content.",
    parameters={
        "type": "object",
        "properties": {
            "path": {"type": "string"},
            "content": {"type": "string"},
        },
        "required": ["path", "content"],
    },
)
def write_file(args: dict[str, Any], ctx: ToolContext) -> str:
    path = ctx.resolve(args["path"])
    path.parent.mkdir(parents=True, exist_ok=True)
    content = args.get("content", "")
    path.write_text(content, encoding="utf-8")
    return f"wrote {len(content)} chars to {ctx.relative(path)}"


@tool(
    description=(
        "Edit a file by exact string replacement. `old` must appear exactly once. "
        "Include enough surrounding text to make it unique."
    ),
    parameters={
        "type": "object",
        "properties": {
            "path": {"type": "string"},
            "old": {"type": "string", "description": "Exact text to replace"},
            "new": {"type": "string", "description": "Replacement text"},
        },
        "required": ["path", "old", "new"],
    },
)
def edit_file(args: dict[str, Any], ctx: ToolContext) -> str:
    path = ctx.resolve(args["path"])
    if not path.is_file():
        raise ToolError(f"no such file: {args['path']}")
    text = path.read_text(encoding="utf-8")
    old, new = args["old"], args["new"]
    count = text.count(old)
    if count == 0:
        raise ToolError("old text not found — read the file again and match exactly")
    if count > 1:
        raise ToolError(f"old text appears {count} times; add more context to make it unique")
    path.write_text(text.replace(old, new, 1), encoding="utf-8")
    return f"edited {ctx.relative(path)}"


@tool(
    description="List a directory: names, sizes, directories first.",
    parameters={
        "type": "object",
        "properties": {"path": {"type": "string", "description": "Defaults to the workspace root"}},
    },
)
def list_dir(args: dict[str, Any], ctx: ToolContext) -> str:
    path = ctx.resolve(args.get("path") or ".")
    if not path.is_dir():
        raise ToolError(f"not a directory: {args.get('path')}")
    entries = sorted(path.iterdir(), key=lambda p: (p.is_file(), p.name.lower()))
    if not entries:
        return "(empty)"
    rows = []
    for entry in entries[:300]:
        if entry.is_dir():
            rows.append(f"  {entry.name}/")
        else:
            rows.append(f"  {entry.name}  ({entry.stat().st_size} B)")
    return "\n".join(rows)


# --- shell -----------------------------------------------------------------

DENY = [
    r"rm\s+-rf?\s+/(\s|$)",
    r"rm\s+-rf?\s+/(etc|usr|bin|var|home|root)(\s|/|$)",
    r":\(\)\s*\{.*\};\s*:",  # fork bomb
    r"\bmkfs\b",
    r"\bdd\s+if=.*of=/dev/",
    r">\s*/dev/(sd|nvme|disk)",
    r"\bshutdown\b|\breboot\b|\bpoweroff\b",
    r"\bchmod\s+-R\s+777\s+/(\s|$)",
    r"\bchown\s+-R\b.*\s/(\s|$)",
]
DESTRUCTIVE = re.compile(r"(^|[;&|]\s*)(rm|rmdir|mv|dd|truncate|git\s+push\s+(-f|--force))\b")


@tool(
    description=(
        "Run a shell command. Use it for anything the file tools cannot do: git, "
        "curl, package scripts, inspecting a repo. Defaults to the workspace root; "
        "pass `cwd` to run somewhere else (a skill's own folder, for instance)."
    ),
    parameters={
        "type": "object",
        "properties": {
            "command": {"type": "string"},
            "cwd": {
                "type": "string",
                "description": "Directory to run in, relative to the workspace or absolute",
            },
            "timeout": {"type": "integer", "description": "Seconds, default 60, max 600"},
        },
        "required": ["command"],
    },
)
def shell(args: dict[str, Any], ctx: ToolContext) -> str:
    command = (args.get("command") or "").strip()
    if not command:
        raise ToolError("empty command")
    for pattern in DENY:
        if re.search(pattern, command):
            raise ToolError(f"refused: command matches a destructive pattern ({pattern})")
    if DESTRUCTIVE.search(command) and ctx.confirm and not ctx.confirm(command):
        raise ToolError("the user declined to run this command")
    cwd = ctx.workspace
    if args.get("cwd"):
        cwd = ctx.resolve(args["cwd"])
        if not cwd.is_dir():
            raise ToolError(f"not a directory: {args['cwd']}")
    timeout = min(max(int(args.get("timeout") or 60), 1), 600)
    try:
        proc = subprocess.run(
            command,
            shell=True,
            cwd=str(cwd),
            capture_output=True,
            text=True,
            timeout=timeout,
            env={**os.environ, "GIT_PAGER": "cat", "PAGER": "cat"},
        )
    except subprocess.TimeoutExpired:
        raise ToolError(f"command timed out after {timeout}s")
    out = (proc.stdout or "").strip()
    err = (proc.stderr or "").strip()
    parts = []
    if out:
        parts.append(out)
    if err:
        parts.append("[stderr]\n" + err)
    parts.append(f"[exit {proc.returncode}]")
    return "\n".join(parts)[:MAX_OUTPUT]


# --- web -------------------------------------------------------------------

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) openlapa/1.0"


@tool(
    description="Search the web. Returns titles, URLs and snippets.",
    parameters={
        "type": "object",
        "properties": {
            "query": {"type": "string"},
            "num": {"type": "integer", "description": "How many results, default 5"},
        },
        "required": ["query"],
    },
)
def web_search(args: dict[str, Any], ctx: ToolContext) -> str:
    query = args["query"]
    num = min(int(args.get("num") or 5), 10)
    key = os.environ.get("LAPA_SERPER_KEY", "")
    with httpx.Client(timeout=30, follow_redirects=True, headers={"User-Agent": UA}) as client:
        if key:
            resp = client.post(
                "https://google.serper.dev/search",
                headers={"X-API-KEY": key, "Content-Type": "application/json"},
                json={"q": query, "num": num},
            )
            if resp.status_code == 200:
                data = resp.json()
                rows = []
                for item in (data.get("organic") or [])[:num]:
                    rows.append(
                        f"- {item.get('title')}\n  {item.get('link')}\n  {item.get('snippet', '')}"
                    )
                if rows:
                    return "\n".join(rows)
        # DuckDuckGo HTML fallback, no key needed
        resp = client.post("https://html.duckduckgo.com/html/", data={"q": query})
        if resp.status_code >= 400:
            raise ToolError(f"search failed ({resp.status_code})")
        rows = []
        for match in re.finditer(
            r'<a rel="nofollow" class="result__a" href="([^"]+)">(.*?)</a>.*?'
            r'class="result__snippet"[^>]*>(.*?)</a>',
            resp.text,
            re.S,
        ):
            url, title, snippet = match.groups()
            rows.append(f"- {_clean(title)}\n  {url}\n  {_clean(snippet)}")
            if len(rows) >= num:
                break
        return "\n".join(rows) if rows else "no results"


@tool(
    description="Fetch a URL and return it as readable text.",
    parameters={
        "type": "object",
        "properties": {
            "url": {"type": "string"},
            "max_chars": {"type": "integer", "description": "Default 8000"},
        },
        "required": ["url"],
    },
)
def web_fetch(args: dict[str, Any], ctx: ToolContext) -> str:
    url = args["url"]
    limit = min(int(args.get("max_chars") or 8000), 40_000)
    with httpx.Client(timeout=40, follow_redirects=True, headers={"User-Agent": UA}) as client:
        resp = client.get(url)
    if resp.status_code >= 400:
        raise ToolError(f"fetch returned {resp.status_code}")
    text = resp.text
    if "html" in resp.headers.get("content-type", ""):
        text = _html_to_text(text)
    return text[:limit]


def _clean(value: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", value or "")).strip()


def _html_to_text(raw: str) -> str:
    raw = re.sub(r"(?is)<(script|style|noscript|svg)[^>]*>.*?</\1>", " ", raw)
    raw = re.sub(r"(?is)<br\s*/?>|</p>|</div>|</li>|</h[1-6]>", "\n", raw)
    text = _clean(raw)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n\n", text)
    return text.strip()


# --- memory ----------------------------------------------------------------


@tool(
    description="Append a line to today's memory log (memory/YYYY-MM-DD.md). Use for things that happened.",
    parameters={
        "type": "object",
        "properties": {"note": {"type": "string"}},
        "required": ["note"],
    },
)
def remember(args: dict[str, Any], ctx: ToolContext) -> str:
    path = memory.append_daily(ctx.workspace, args["note"])
    return f"logged to {ctx.relative(path)}"


@tool(
    description="Update long-term memory (MEMORY.md): append a fact, or replace a `## section`.",
    parameters={
        "type": "object",
        "properties": {
            "note": {"type": "string", "description": "A fact to append"},
            "section": {"type": "string", "description": "Section heading to replace"},
            "body": {"type": "string", "description": "New section body (with `section`)"},
        },
    },
)
def update_memory(args: dict[str, Any], ctx: ToolContext) -> str:
    if args.get("section"):
        path = memory.replace_section(ctx.workspace, args["section"], args.get("body", ""))
        return f"updated section «{args['section']}» in {ctx.relative(path)}"
    note = (args.get("note") or "").strip()
    if not note:
        raise ToolError("pass either `note` or `section` + `body`")
    path = memory.append_longterm(ctx.workspace, note)
    return f"appended to {ctx.relative(path)}"


# --- skills ----------------------------------------------------------------


@tool(
    description=(
        "List installed skills with their descriptions. Use when you are unsure "
        "which skill fits the task."
    ),
    parameters={"type": "object", "properties": {}},
)
def skills_list(args: dict[str, Any], ctx: ToolContext) -> str:
    return skills_mod.catalog(ctx.skills) if ctx.skills else "(no skills installed)"


@tool(
    description="Read a skill's full instructions before using it.",
    parameters={
        "type": "object",
        "properties": {"name": {"type": "string"}},
        "required": ["name"],
    },
)
def skill_read(args: dict[str, Any], ctx: ToolContext) -> str:
    skill = skills_mod.find(ctx.skills, args["name"])
    if not skill:
        available = ", ".join(s.name for s in ctx.skills) or "none"
        raise ToolError(f"no skill {args['name']!r}; available: {available}")
    return skills_mod.read_skill(skill)


# --- misc ------------------------------------------------------------------


@tool(
    description="Current date and time (UTC and local).",
    parameters={"type": "object", "properties": {}},
)
def now(args: dict[str, Any], ctx: ToolContext) -> str:
    utc = datetime.now(timezone.utc)
    local = datetime.now()
    return (
        f"UTC: {utc.strftime('%Y-%m-%d %H:%M:%S')}\n"
        f"Local: {local.strftime('%Y-%m-%d %H:%M:%S %Z')}\n"
        f"Unix: {int(utc.timestamp())}"
    )


@tool(
    description="Move a file to the system trash (or a .trash folder) instead of deleting it.",
    warn=True,
    parameters={
        "type": "object",
        "properties": {"path": {"type": "string"}},
        "required": ["path"],
    },
)
def trash(args: dict[str, Any], ctx: ToolContext) -> str:
    path = ctx.resolve(args["path"])
    if not path.exists():
        raise ToolError(f"no such path: {args['path']}")
    target_dir = ctx.workspace / ".trash"
    target_dir.mkdir(exist_ok=True)
    dest = target_dir / f"{path.name}.{int(datetime.now().timestamp())}"
    shutil.move(str(path), str(dest))
    return f"moved {args['path']} to {ctx.relative(dest)}"
