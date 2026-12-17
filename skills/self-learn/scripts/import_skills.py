#!/usr/bin/env python3
"""Import skills from another agent's repo into this one's own skill root.

Reads SKILL.md files from reference repos (OpenFang bundles 70+, in exactly the
format this agent uses: frontmatter `name` + `description`, then instructions),
optionally copies their bundled scripts, and rewrites them as this agent's own:
paths fixed, a note on where it came from, and an explicit "verify before you
trust it" line, because an imported instruction was written for another machine.

    python3 health.py                      # what is importable, grouped
    python3 health.py --list openfang      # every skill a repo offers
    python3 health.py --plan openfang      # what would be imported
    python3 health.py --import openfang --only code-reviewer,docker
    python3 health.py --import openfang    # everything, skipping name clashes
"""
import argparse
import json
import os
import re
import shutil
import sys
from collections import defaultdict

FRONT = re.compile(r"^---\s*\n(.*?)\n---\s*\n?", re.S)
SKIP_DIRS = {".git", "node_modules", "target", "dist", "build", "__pycache__", ".venv"}


def parse_front(text):
    m = FRONT.match(text)
    if not m:
        return {}, text
    meta = {}
    for line in m.group(1).splitlines():
        line = line.strip()
        if not line or line.startswith("#") or ":" not in line:
            continue
        k, _, v = line.partition(":")
        meta[k.strip()] = v.strip().strip('"').strip("'")
    return meta, text[m.end():]


def find_skills(root):
    out = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".")]
        if "SKILL.md" in filenames:
            path = os.path.join(dirpath, "SKILL.md")
            try:
                with open(path, encoding="utf-8", errors="replace") as fh:
                    text = fh.read()
            except OSError:
                continue
            meta, body = parse_front(text)
            out.append(
                {
                    "path": path,
                    "dir": dirpath,
                    "name": meta.get("name") or os.path.basename(dirpath),
                    "description": meta.get("description", "").strip(),
                    "body": body.strip(),
                    "extra": {k: v for k, v in meta.items() if k not in ("name", "description")},
                }
            )
    return out


def scan(root):
    groups = defaultdict(list)
    for skill in find_skills(root):
        rel = os.path.relpath(skill["dir"], root)
        top = rel.split(os.sep)[0]
        groups[top].append(skill)
    return groups


def slug(name):
    s = re.sub(r"[^a-z0-9._-]+", "-", name.strip().lower()).strip("-")
    return s or "skill"


def rewrite(skill, source_repo, conflict_note=None):
    """Make an imported skill honest about being imported."""
    note = [
        "",
        "---",
        "",
        f"> Imported from the `{source_repo}` reference repo. Its instructions were "
        "written for a different machine: before trusting a command, check it exists "
        "here and the paths match. Fix what is wrong rather than following it blindly.",
    ]
    if conflict_note:
        note.append(f"> {conflict_note}")
    body = skill["body"].rstrip() + "\n" + "\n".join(note) + "\n"
    meta = {"name": slug(skill["name"]), "description": skill["description"] or skill["name"]}
    for k, v in skill["extra"].items():
        meta[k] = v
    header = "---\n" + "\n".join(f"{k}: {v}" for k, v in meta.items()) + "\n---\n\n"
    return header + body


def import_skills(root, dest, repo_name, only=None, copy_scripts=True):
    dest = os.path.abspath(dest)
    os.makedirs(dest, exist_ok=True)
    imported, skipped, clashes = [], [], []

    for skill in find_skills(root):
        name = slug(skill["name"])
        if only and name not in only:
            continue
        if not skill["description"]:
            skipped.append((name, "no description"))
            continue
        target = os.path.join(dest, name)
        note = None
        if os.path.exists(target):
            target = f"{target}--{slug(repo_name)}"
            note = f"Renamed on import: a skill called `{name}` already existed here."
            clashes.append(name)
        os.makedirs(target, exist_ok=True)
        with open(os.path.join(target, "SKILL.md"), "w", encoding="utf-8") as fh:
            fh.write(rewrite(skill, repo_name, note))
        copied = []
        if copy_scripts:
            for entry in os.listdir(skill["dir"]):
                src = os.path.join(skill["dir"], entry)
                if entry in ("SKILL.md",) or not os.path.isfile(src):
                    continue
                if os.path.getsize(src) > 512 * 1024:
                    continue
                shutil.copy2(src, os.path.join(target, entry))
                copied.append(entry)
        imported.append({"name": os.path.basename(target), "files": ["SKILL.md"] + copied})
    return imported, skipped, clashes


def cmd_health(args):
    print(f"skill root: {args.dest}")
    existing = set()
    if os.path.isdir(args.dest):
        existing = {d for d in os.listdir(args.dest) if os.path.isdir(os.path.join(args.dest, d))}
    print(f"installed:  {len(existing)}")
    print(f"repos:      {args.roots}")
    print()
    total = 0
    for root in args.roots.split(":"):
        root = root.strip()
        if not os.path.isdir(root):
            print(f"! {root} — not found")
            continue
        groups = scan(root)
        count = sum(len(v) for v in groups.values())
        total += count
        repo = os.path.basename(root.rstrip("/"))
        print(f"{repo}: {count} skills")
        for top, skills in sorted(groups.items(), key=lambda kv: -len(kv[1])):
            clash = sum(1 for s in skills if slug(s["name"]) in existing)
            flag = f"  ({clash} name clash)" if clash else ""
            print(f"  {top}/ — {len(skills)}{flag}")
    print(f"\ntotal importable: {total}")
    return 0


def cmd_list(args):
    root = os.path.join(args.roots.split(":")[0], args.repo)
    if not os.path.isdir(root):
        print(f"ERROR: no such repo: {root}", file=sys.stderr)
        return 1
    for skill in sorted(find_skills(root), key=lambda s: s["name"]):
        desc = skill["description"][:70]
        print(f"{slug(skill['name']):28} {desc}")
    return 0


def cmd_import(args):
    root = None
    for candidate in args.roots.split(":"):
        candidate = candidate.strip()
        if os.path.basename(candidate.rstrip("/")) == args.repo:
            root = candidate
            break
    if root is None:
        root = os.path.join(args.roots.split(":")[0], args.repo)
    if not os.path.isdir(root):
        print(f"ERROR: no such repo: {root}", file=sys.stderr)
        return 1
    only = {slug(x) for x in args.only.split(",")} if args.only else None
    imported, skipped, clashes = import_skills(
        root, args.dest, args.repo, only=only, copy_scripts=not args.no_scripts
    )
    print(json.dumps({"imported": imported, "skipped": skipped, "clashes": clashes}, indent=1))
    print(f"\nimported {len(imported)} skills into {args.dest}", file=sys.stderr)
    return 0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--roots", default="/root/.openclaw/workspace/projects/reference-repos")
    parser.add_argument("--dest", default="/root/.openclaw/workspace/lapa-runtime/skills")
    sub = parser.add_subparsers(dest="cmd")

    sub.add_parser("health")

    p_list = sub.add_parser("list")
    p_list.add_argument("repo")

    p_imp = sub.add_parser("import")
    p_imp.add_argument("repo")
    p_imp.add_argument("--only", default="")
    p_imp.add_argument("--no-scripts", action="store_true")

    args = parser.parse_args()
    if args.cmd == "list":
        return cmd_list(args)
    if args.cmd == "import":
        return cmd_import(args)
    return cmd_health(args)


if __name__ == "__main__":
    sys.exit(main())
