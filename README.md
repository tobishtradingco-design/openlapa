# OpenLapa 🐾

A small, self-hosted personal assistant. Not a chatbot library — a working agent
you run on your own box: it holds memory across sessions, reads skills, calls
tools, and talks to you over Telegram, a CLI or a web page.

The whole thing is ~2 000 lines and three dependencies. You bring an
OpenAI-compatible API key (OpenAI, OpenRouter, Ollama, vLLM, LM Studio — anything
that speaks `/v1/chat/completions`).

```
YOU ──► Telegram / CLI / web
             │
        agent loop  ──►  tools (files, shell, web, memory, skills)
             │
      memory files (SOUL / USER / MEMORY / memory/*.md)
```

## Why

Most "AI assistant" projects are either a thin wrapper around a chat API or a
framework you have to learn before you can say hello. This one is opinionated
about the parts that actually matter day to day:

- **Memory in plain files.** `SOUL.md`, `USER.md`, `MEMORY.md`, `memory/2026-01-01.md`.
  Human-readable, greppable, editable by hand, and they survive a restart because
  they are just files. No vector database, no embeddings, no lock-in.
- **Skills, not plugins.** A skill is a folder with a `SKILL.md`: frontmatter
  (`name`, `description`) plus markdown instructions and optional scripts. The
  model sees only names and descriptions until it decides a skill is relevant, then
  reads the body. Progressive disclosure keeps the prompt small and lets you teach
  the assistant a new trick by writing a text file.
- **Tools with guardrails.** Read/write/edit files inside the workspace, run shell
  commands (with a deny list and a confirmation hook for anything destructive),
  search the web, delegate to skills.
- **Channels are adapters.** The agent is channel-agnostic. Telegram, CLI and HTTP
  are ~100 lines each; adding Slack or email is the same shape.

## Quick start

```bash
git clone https://github.com/tobishtradingco-design/openlapa && cd openlapa
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt

cp .env.example .env
# edit .env: at minimum LAPA_API_KEY and LAPA_MODEL

.venv/bin/python -m lapa            # terminal chat
```

Open the web chat instead:

```bash
.venv/bin/python -m lapa serve      # http://127.0.0.1:8000
```

Telegram:

```bash
export LAPA_TELEGRAM_TOKEN=123456:AA...   # from @BotFather
.venv/bin/python -m lapa telegram
```

Docker:

```bash
docker compose up -d
```

## Configuration

Everything comes from the environment (or `.env`):

| Variable | Default | What it does |
|---|---|---|
| `LAPA_API_KEY` | — | key for the model provider |
| `LAPA_BASE_URL` | `https://api.openai.com/v1` | any OpenAI-compatible endpoint |
| `LAPA_MODEL` | `gpt-4o-mini` | model id |
| `LAPA_WORKSPACE` | `./workspace` | where memory, sessions and files live |
| `LAPA_SKILLS_DIR` | `./skills` | skill folders |
| `LAPA_EXTRA_SKILLS` | — | more skill roots, `:`-separated; read after `LAPA_SKILLS_DIR` |
| `LAPA_TELEGRAM_TOKEN` | — | bot token; empty means Telegram off |
| `LAPA_TELEGRAM_ALLOW` | — | comma-separated user ids allowed to talk to the bot |
| `LAPA_MAX_STEPS` | `12` | tool-call iterations per turn |
| `LAPA_TEMPERATURE` | `0.7` | |
| `LAPA_WEB_TOKEN` | — | if set, the web chat asks for it |
| `LAPA_BASE_PATH` | `/` | where the web app is mounted (e.g. `/chat/`) |

Branding is configuration, not code:

| Variable | Default |
|---|---|
| `LAPA_BRAND_NAME` | `openlapa` |
| `LAPA_BRAND_TAGLINE` | `a small self-hosted assistant` |
| `LAPA_BRAND_GLYPH` | `🐾` |
| `LAPA_BRAND_ACCENT` | `#2b6cf6` |
| `LAPA_BRAND_ACCENT_SOFT` | `#1d2a44` |

Drop your own `brand-256.png`, `favicon-32.png`, `apple-touch-icon.png` and
`icon-512.png` into `lapa/channels/templates/static/` and the page picks them up.
`IDENTITY.md` in the workspace still wins over the brand name — the file is the
assistant's own memory of who it is, the variables are the deployment's default.

## The workspace

The workspace is the assistant's home — the only place it can write by default:

```
workspace/
├── SOUL.md            who it is (tone, personality) — yours to rewrite
├── IDENTITY.md        name and emoji
├── USER.md            facts about you
├── MEMORY.md          curated long-term memory
├── AGENTS.md          standing instructions ("always answer in Russian")
├── memory/
│   └── 2026-01-14.md  daily raw log, one file per day
└── sessions/
    └── <id>.json      conversation history
```

`SOUL.md`, `USER.md`, `MEMORY.md` and `AGENTS.md` are assembled into the system
prompt on every turn. The last two days of `memory/` come along too. That is the
entire memory system, and it is surprisingly hard to beat.

On first run the workspace is scaffolded with sane templates.

## Tools

| Tool | What it does |
|---|---|
| `read_file` / `write_file` / `edit_file` | file access inside the workspace; `edit_file` does exact string replacement |
| `list_dir` | directory listing with sizes |
| `shell` | run a command, deny list for `rm -rf /`, `mkfs`, fork bombs…; `confirm` hook for destructive verbs |
| `web_search` | Serper if `LAPA_SERPER_KEY` is set, otherwise DuckDuckGo HTML |
| `web_fetch` | fetch a URL as readable text |
| `remember` | append to today's `memory/` log |
| `update_memory` | rewrite a section of `MEMORY.md` |
| `skills_list` / `skill_read` | progressive disclosure of skills |
| `now` | date and time |

Adding a tool is one decorator:

```python
from lapa.tools import tool

@tool(description="Roll dice, e.g. 2d6")
async def dice(args, ctx):
    n, d = map(int, args["roll"].split("d"))
    return str(sum(random.randint(1, d) for _ in range(n)))
```

The JSON schema is generated from a small `params` declaration, or pass a raw
schema. Tools receive `(args: dict, ctx: ToolContext)` where `ctx` has
`workspace`, `session_id`, `confirm()` and `log()`.

## Skills

```
skills/weather/
├── SKILL.md
└── scripts/forecast.sh
```

```markdown
---
name: weather
description: Current weather and short forecasts. Use on «what's it like outside».
---
# Weather
Run `python3 scripts/forecast.py "<city>"` and answer in one line…
```

Several roots are allowed — `LAPA_EXTRA_SKILLS=a:b` reads them after `LAPA_SKILLS_DIR`,
and on a name clash the later root wins. That is how a stock set of skills can stay
read-only and shared while you add your own next to it.

The system prompt lists `name — description` for every skill. When the model
decides one is relevant it calls `skill_read`, gets the full markdown plus the
skill's absolute directory, and follows it. `shell` takes an optional `cwd`, so a
skill runs its own scripts with `cwd` set to that directory.

That is the whole plugin system. Two example skills ship with the repo.


## Teaching it new tricks

The agent can extend itself. Three tools and one skill:

| Tool | What it does |
|---|---|
| `repo_clone` | shallow-clone a repo into `repos/` to read |
| `repo_map` | languages, docs, entry points, biggest files — one screen |
| `skill_write` | write a skill (SKILL.md + optional scripts) into its own root |
| `skill_mine` / `skill_remove` | list or trash skills it wrote itself |

The `self-learn` skill holds the workflow: map first, read one entry point, decide
what is *transferable*, then write a capability — not a summary. A written skill is
live for the next turn, because the agent reloads its skill roots after every turn.

Skills it writes go to `$LAPA_USER_SKILLS_DIR` (default `<workspace>/skills`), which
loads **after** every read-only root — so the agent can override a stock skill
without editing it.

### Importing skills that already exist

`skills/self-learn/scripts/import_skills.py` reads `SKILL.md` folders out of other
agents' repos and rewrites them as your own, with a note on where they came from:

```bash
python3 skills/self-learn/scripts/import_skills.py health        # what's out there
python3 skills/self-learn/scripts/import_skills.py list openfang # what a repo offers
python3 skills/self-learn/scripts/import_skills.py import openfang --only kubernetes,docker
```

Imported instructions were written for another machine — each import carries a
warning to verify its commands before trusting them. That is deliberate.

## Safety

- File tools are jailed to the workspace (`resolve()` + prefix check, symlinks
  resolved). Set `LAPA_ALLOW_OUTSIDE=1` to lift it.
- `shell` refuses a deny list of catastrophic patterns and, for verbs like `rm`,
  `git push --force`, `dd`, `mkfs`, asks the channel's `confirm()` callback. The
  CLI prompts on the terminal; Telegram and web get an inline yes/no.
- The web chat is single-user; put it behind `LAPA_WEB_TOKEN` or a reverse proxy
  if it is reachable from the internet.

It is still an agent with shell access. Run it in a container or a VM, not on a
laptop full of tax returns.

## Tests

```bash
.venv/bin/python -m pytest -q
```

The suite uses a fake LLM, so it runs offline and in under a second.

## Layout

```
lapa/
├── __main__.py     entrypoint: chat / serve / telegram
├── agent.py        the loop: messages → model → tools → messages
├── llm.py          OpenAI-compatible client with tool calling
├── config.py       env parsing, workspace scaffolding
├── prompts.py      system-prompt assembly
├── memory.py       read/append memory files
├── skills.py       skill discovery and loading
├── sessions.py     JSON-per-session history
├── tools/          registry + built-in tools
└── channels/       cli.py, telegram.py, web.py
```

## License

MIT — do what you want, no warranty.

## Status

0.1.0 — working: agent loop, tools, memory, skills, CLI/web/Telegram, 19 offline
tests green, Docker image builds from source. Not yet published to a remote.
