# Project: openlapa

A from-scratch, open-source, self-hosted personal assistant — the user asked for
A + B + C: publish their setup, build their own, and make it theirs.

## Where it stands (2026-12-17)

- v0.1.0 complete and committed locally (branch `main`, commit 479e24c).
- 2 129 LOC across `lapa/`, `skills/`, `tests/`. 19 offline tests pass.
- Verified live: CLI, web chat (`/healthz`, `/`, `/api/chat` with a fake
  OpenAI-compatible server), weather skill against wttr.in.
- Docker: `Dockerfile` + `docker-compose.yml` written, not yet built.

## Open questions

- GitHub account / org and repo name — not decided. Not pushed anywhere.
- Whether to build the image and push a registry tag.
