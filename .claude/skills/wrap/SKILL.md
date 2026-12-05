---
name: wrap
description: Make the user's Agent Wrap, a Wrapped-style year-in-review of their Claude Code usage, from local logs. Use when the user asks for their wrap, recap, year in review, or "Claude Code Wrapped".
---

# Make my Agent Wrap

Follow `AGENTS.md` at the repository root, steps 1 to 5, in order:

1. Check `python3 --version` (3.8+) and that `~/.claude/projects` (or `$CLAUDE_CONFIG_DIR/projects`) exists.
2. Ask in a single message only what's missing: the name for the cards, the **theme** (`neon`: bold and colorful, the default; or `claude`: warm and editorial, with the Wrappy mascot), the period (default: this year), and whether they'll share it publicly (then use `--redact`). If the user's message already answers these, don't ask. If you have a multiple-choice question tool, use it for the theme.
3. Run `python3 wrap.py` with those options, including `--theme neon` or `--theme claude`.
4. Read `wrap-output/stats.json` and write `wrap-output/narrative.json` with one grounded caption per card, following the caption rules in AGENTS.md. Then re-run with the same options plus `--narrative wrap-output/narrative.json`.
5. Give the user the path to `wrap-output/wrap.html`, the headline in one line, the 30-day retention tip if `coverage.partial` is true, and the `--redact` tip for public sharing.

Never invent numbers, never upload the logs or stats, and never commit `wrap-output/`.
