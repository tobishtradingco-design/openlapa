---
name: repo-recap
description: Summarises a git repository — current branch, what changed recently, what is uncommitted, what looks risky. Use on «what's the state of this repo», «summarise the last week of commits», «что тут происходит в гите».
---

# Repo recap

A short, opinionated answer about a repository, not a dump of `git log`.

1. Gather the facts, with `shell`'s `cwd` set to this skill's directory:

   ```bash
   python3 scripts/recap.py [path] [--days 7]
   ```

   Defaults to the current directory, last 7 days. It prints branch, upstream
   divergence, commit authors/counts, files changed and uncommitted state.

2. Read it and say what it *means*, in this order:
   - where the repo stands (branch, ahead/behind, dirty or clean)
   - what happened in the window — group by theme, not by commit message
   - what looks unfinished or risky: uncommitted work, files touched by everyone,
     long-lived branches, a week with no commits

3. Three to six lines. No bullet dump of every commit. If the user asked
   "what should I do next", end with one concrete suggestion.

If the path is not a git repository, say so in one line and stop.
