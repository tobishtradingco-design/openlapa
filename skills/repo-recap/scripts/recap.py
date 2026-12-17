#!/usr/bin/env python3
"""Summarise a git repo's state as plain text facts."""
import argparse
import subprocess
import sys
from collections import Counter


def git(*args: str, cwd: str = ".") -> str:
    try:
        out = subprocess.run(
            ["git", *args], cwd=cwd, capture_output=True, text=True, timeout=30
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return f"<git failed: {exc}>"
    if out.returncode != 0:
        return f"<git {args[0]} failed: {out.stderr.strip()[:200]}>"
    return out.stdout.strip()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("path", nargs="?", default=".")
    parser.add_argument("--days", type=int, default=7)
    args = parser.parse_args()

    if git("rev-parse", "--is-inside-work-tree", cwd=args.path) != "true":
        print(f"not a git repository: {args.path}")
        return 0

    branch = git("rev-parse", "--abbrev-ref", "HEAD", cwd=args.path)
    print(f"branch: {branch}")

    upstream = git("rev-parse", "--abbrev-ref", "@{upstream}", cwd=args.path)
    if not upstream.startswith("<"):
        counts = git("rev-list", "--left-right", "--count", f"{upstream}...HEAD", cwd=args.path)
        if not counts.startswith("<"):
            behind, ahead = counts.split()
            print(f"upstream: {upstream} (ahead {ahead}, behind {behind})")
    else:
        print("upstream: none")

    since = f"--since={args.days} days ago"
    log = git("log", since, "--pretty=%h|%an|%s", cwd=args.path)
    if log.startswith("<") or not log:
        print(f"commits (last {args.days}d): 0")
    else:
        rows = [line for line in log.splitlines() if line.strip()]
        authors = Counter(row.split("|")[1] for row in rows if "|" in row)
        print(f"commits (last {args.days}d): {len(rows)}")
        print("authors: " + ", ".join(f"{name} ({n})" for name, n in authors.most_common()))
        for row in rows[:12]:
            print("  " + row.replace("|", " · "))

    changed = git("diff", "--name-only", "HEAD", cwd=args.path)
    staged = git("diff", "--cached", "--name-only", cwd=args.path)
    files = [f for f in (changed + "\n" + staged).splitlines() if f.strip()]
    print(f"uncommitted files: {len(set(files))}")
    for name in sorted(set(files))[:15]:
        print("  " + name)

    branches = git("branch", "--sort=-committerdate", "--format=%(refname:short)|%(committerdate:short)", cwd=args.path)
    if not branches.startswith("<"):
        lines = [line for line in branches.splitlines() if line.strip()][:8]
        print("branches (recent): " + ", ".join(line.replace("|", " @") for line in lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
