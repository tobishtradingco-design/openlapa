---
name: self-learn
description: Grows your own abilities — clone a repo, study it, import skills another agent already wrote, and write new skills of your own. Use on «study this repo», «learn from …», «teach yourself X», «add a skill for …», «import skills», «что нового в этом проекте», or when a task keeps repeating and deserves a skill.
---

# Self-learn

You can extend yourself. Three moves: **study** a codebase, **import** skills that
already exist somewhere, **write** a skill of your own. A skill you write is not a
note — it is a folder in your own skill root with a `SKILL.md` and, when it needs
one, a working script. Next turn `skill_read` finds it like any other.

Your writable root is `$LAPA_USER_SKILLS_DIR` (default `<workspace>/skills`). It
loads *after* the shared read-only roots, so a skill you write overrides a stock
one of the same name.

## 0. Always start here: what can I already do?

```bash
python3 scripts/import_skills.py health
```

Lists every skill available in the reference repos, grouped by repo, with name
clashes against what you already have. Check this **before** studying anything —
someone may have already written the skill you were about to write.

## 1. Import before you reinvent

Hundreds of skills already exist in the reference repos, in this exact format.

```bash
python3 scripts/import_skills.py list openfang          # what it offers
python3 scripts/import_skills.py import openfang --only kubernetes,docker,git-expert
python3 scripts/import_skills.py import opencode        # all of them
```

Each import lands in your skill root with a note saying where it came from and a
warning to verify its commands before trusting them. That warning is not
decoration: an imported instruction was written for another machine.

After importing, if the skill names a tool you do not have, either install it or
fix the skill. Do not leave a skill that tells you to run something that is not
there.

## 2. Study a repo you do not have skills for

Map it before reading — alphabetical reading burns context and tells you nothing.

```bash
python3 scripts/analyze.py <path-to-repo>     # languages, docs, entry points, biggest files
# or
repo_map path=repos/<name>
```

Then read, in this order, stopping as soon as you have what you need:

1. `README.md` — the claim. Note what it says it is *for*.
2. `AGENTS.md` / `CLAUDE.md` — how its authors want an agent to work in it. In an
   agent repo this is often the most valuable file.
3. the manifest (`package.json`, `pyproject.toml`, `Cargo.toml`, `go.mod`) — real
   dependencies tell you what it actually does.
4. **one** entry point, end to end. One.
5. tests, only if the entry point was unclear.

For a big repo the answer is usually "one idea plus one file", not "understand
everything". Say which file matters and stop.

## 3. Extract the transferable thing

Three sentences, in your own words:

- What problem does this solve that I could hit again?
- What is the smallest correct shape of the solution — the shape, not the product?
- What would go wrong if I did it casually?

If all three are weak, the repo has nothing for you. Write no skill. That is a
valid outcome and better than a shelf of thin summaries.

## 4. Write the skill

```text
skill_write(
  name="agent-pack",
  description="Designs and validates a declarative autonomous agent package; use when packaging a recurring job.",
  body="# Agent pack\n\n…",
  scripts={"scripts/preflight.py": "…"}
)
```

Rules that actually matter:

- **First line is a trigger.** The description is all you see in the catalogue, so
  repeat the trigger in the body for when you are reading it.
- **Imperative, numbered steps.** Not prose about the repo.
- **Real paths and real commands.** `ref/foo.rs:120`, not "the core file".
- **One worked example, verified.** If you could not run it, write "unverified" —
  do not imply success.
- Under ~80 lines. A skill nobody can skim is a skill nobody reads.
- Name it for the **capability**, not the source: `tool-loop-guard`, not
  `openfang-study`.

After writing, read it back with `skill_read` and check the instructions match
the files on disk. Then describe what you kept and what you deliberately left.

## 5. When to learn unprompted

The same task three times with the same steps is a skill waiting to be written.
Write it, use it, mention it in one line. Never write a skill for a one-off, and
never write one you have not tested at least once.

## Safety

Cloning runs nothing, but a repo may ship a hostile build script. Never run
`npm install`, `pip install -r`, `make`, or any `postinstall` hook from a repo you
just cloned "to see if it works". Read it. Running third-party install scripts
needs the user's explicit yes, in its own message.
