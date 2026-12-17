#!/usr/bin/env python3
"""What is in a repo, in one screen — so an agent can decide what to read.

Prints: languages, docs present, entry points, test setup, and the handful of
files that usually carry the idea. Read-only; never runs anything it finds.

    python3 analyze.py <path> [--json]
"""
import argparse
import json
import os
import sys
from collections import Counter

SKIP = {
    ".git", "node_modules", ".venv", "venv", "target", "dist", "build",
    "__pycache__", ".next", "vendor", "third_party", ".pytest_cache",
    "coverage", ".mypy_cache", "site-packages",
}
DOCS = ["README.md", "README.rst", "readme.md", "AGENTS.md", "CLAUDE.md",
        "CONTRIBUTING.md", "ARCHITECTURE.md", "docs"]
MANIFESTS = ["package.json", "pyproject.toml", "setup.py", "requirements.txt",
             "Cargo.toml", "go.mod", "pom.xml", "build.gradle", "Gemfile",
             "composer.json", "Makefile", "CMakeLists.txt", "docker-compose.yml"]
ENTRY_HINTS = ["main.py", "cli.py", "__main__.py", "index.ts", "index.js",
               "main.rs", "main.go", "app.py", "server.py", "agent.py"]
TEST_HINTS = ["tests", "test", "__tests__", "spec", "pytest.ini", "tox.ini",
              "jest.config.js", "vitest.config.ts"]

LANG_BY_EXT = {
    ".py": "Python", ".rs": "Rust", ".ts": "TypeScript", ".tsx": "TypeScript",
    ".js": "JavaScript", ".jsx": "JavaScript", ".go": "Go", ".java": "Java",
    ".c": "C", ".h": "C", ".cpp": "C++", ".hpp": "C++", ".f90": "Fortran",
    ".f": "Fortran", ".rb": "Ruby", ".php": "PHP", ".cs": "C#", ".swift": "Swift",
    ".kt": "Kotlin", ".md": "Markdown", ".toml": "TOML", ".yml": "YAML",
    ".yaml": "YAML", ".json": "JSON", ".sh": "Shell",
}


def walk(root):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP and not d.startswith(".")]
        for name in filenames:
            yield os.path.join(dirpath, name)


def analyze(root):
    root = os.path.abspath(root)
    if not os.path.isdir(root):
        return {"error": f"not a directory: {root}"}

    langs = Counter()
    total = 0
    by_size = []
    code_files = []

    for path in walk(root):
        total += 1
        ext = os.path.splitext(path)[1].lower()
        try:
            size = os.path.getsize(path)
        except OSError:
            continue
        lang = LANG_BY_EXT.get(ext)
        if lang:
            langs[lang] += 1
        if lang not in ("Markdown", "JSON", "YAML", "TOML"):
            code_files.append(path)
        by_size.append((size, os.path.relpath(path, root)))

    by_size.sort(reverse=True)
    code_lines = sum(1 for p in code_files)

    docs = [d for d in DOCS if os.path.exists(os.path.join(root, d))]
    manifests = [m for m in MANIFESTS if os.path.exists(os.path.join(root, m))]
    tests = [t for t in TEST_HINTS if os.path.exists(os.path.join(root, t))]

    entries = []
    for path in code_files:
        name = os.path.basename(path)
        if name in ENTRY_HINTS:
            entries.append(os.path.relpath(path, root))

    return {
        "root": root,
        "name": os.path.basename(root),
        "files": total,
        "code_files": code_lines,
        "languages": dict(langs.most_common(8)),
        "docs": docs,
        "manifests": manifests,
        "tests": tests,
        "entry_points": sorted(set(entries))[:12],
        "largest": [{"kb": s // 1024, "path": p} for s, p in by_size[:12]],
    }


def render(data):
    if "error" in data:
        return f"ERROR: {data['error']}"
    out = [f"repo: {data['name']}", f"files: {data['files']} ({data['code_files']} code)"]
    out.append("languages: " + ", ".join(f"{k} {v}" for k, v in data["languages"].items()))
    out.append("docs: " + (", ".join(data["docs"]) or "none"))
    out.append("manifests: " + (", ".join(data["manifests"]) or "none"))
    out.append("tests: " + (", ".join(data["tests"]) or "none"))
    if data["entry_points"]:
        out.append("entry points: " + ", ".join(data["entry_points"]))
    out.append("largest files:")
    for row in data["largest"]:
        out.append(f"  {row['kb']:>6} KB  {row['path']}")
    return "\n".join(out)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("path")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    data = analyze(args.path)
    if "error" in data:
        print(f"ERROR: {data['error']}", file=sys.stderr)
        return 1
    print(json.dumps(data, indent=2) if args.json else render(data))
    return 0


if __name__ == "__main__":
    sys.exit(main())
