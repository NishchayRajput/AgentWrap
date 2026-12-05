# AGENTS.md: how to make someone's Agent Wrap

This file is for coding agents (Claude Code, Codex, Cursor, Gemini CLI, Aider and others).
If a user opens this repository and asks for their **wrap**, **recap**, **year in review**
or "my Claude Code Wrapped", follow the steps below. Humans can read README.md instead.

Agent Wrap reads the user's local Claude Code logs, computes stats with `wrap.py`, and
writes one self-contained HTML page of Wrapped-style story cards. Everything runs on the
user's machine. Nothing is uploaded.

---

## Ground rules

1. **Never invent numbers.** Every stat comes from `wrap-output/stats.json`, which
   `wrap.py` computes. You may only write captions about numbers that are in that file.
2. **Never send the user's logs, stats or prompts anywhere** (no APIs, gists, pastebins or
   uploads) unless the user explicitly asks for that in this conversation.
3. **Never commit `wrap-output/`.** It contains private project names and prompt text.
   It is already in `.gitignore`. Leave it there.
4. **Don't change the user's Claude Code settings** without asking. You may *suggest*
   raising `cleanupPeriodDays` (see step 5).
5. Only Python 3.8+ is needed. Don't install packages: the tool uses only the standard library.

## Step 1: check prerequisites

```bash
python3 --version          # needs 3.8 or newer
ls ~/.claude/projects       # Claude Code transcripts live here
```

If `CLAUDE_CONFIG_DIR` is set, the logs are in `$CLAUDE_CONFIG_DIR/projects` instead.
If there are no transcripts, tell the user and stop. There is nothing to wrap.

## Step 2: ask only what you need

The defaults are sensible. Ask at most these, in one message, and skip any the user
already answered:

- **Name** for the cards (first name or handle), or none.
- **Theme:** `neon` (bold, colorful poster style; the default) or `claude` (warm,
  editorial: terracotta and cream, serif headlines, and Wrappy the pixel mascot).
  If you have a multiple-choice question tool, use it here.
- **Period:** this calendar year (default), `--all`, `--month YYYY-MM`, or `--since/--until`.
- **Sharing:** will they post it publicly? If yes, add `--redact`.

## Step 3: generate the stats and the page

```bash
python3 wrap.py --name "Ada"                 # this year → wrap-output/wrap.html
python3 wrap.py --name "Ada" --theme claude  # warm Claude-style theme
python3 wrap.py --name "Ada" --redact        # safe to share publicly
python3 wrap.py --all                        # everything on disk
python3 wrap.py --month 2026-11              # a monthly wrap
python3 wrap.py --help                       # all options
```

The command prints a one-line summary and writes:

- `wrap-output/stats.json`: every number, as described in `docs/STATS.md`
- `wrap-output/wrap.html`: the story page; open it in a browser

## Step 4 (optional, recommended): write personal captions

This is where an agent adds something a script can't. Read `wrap-output/stats.json` and
write `wrap-output/narrative.json`: one short caption per card, in a warm, playful,
Wrapped-like voice. Then re-render:

```bash
python3 wrap.py --name "Ada" --narrative wrap-output/narrative.json   # keep the same --theme and other options
```

Rules for captions:

- At most ~140 characters each, one or two sentences. Write in the second person ("you").
- Each caption must be grounded in a number or name from `stats.json` for that card.
  Don't repeat the card's headline number. Add a comparison, a pattern or a light joke.
- Write nothing mean, nothing about health or sleep shaming, and no guesses about the
  user's job or private life.
- If `stats.json` has `"redacted": true`, don't mention project names, file names or
  prompt text.
- Skip a card rather than force a caption. Unknown keys are ignored.

Allowed keys (one per card):

| key | card | good material in stats.json |
|---|---|---|
| `intro` | title card | `label`, `coverage` |
| `totals` | hours together | `totals.active_hours`, `totals.agent_hours`, `totals.active_days` |
| `tokens` | tokens | `tokens.*`, `tokens.cache_hit_rate` |
| `code` | lines changed | `totals.lines_added`, `lines_removed`, `files_edited` |
| `projects` | top projects | `top.projects`, `top.branches` |
| `tools` | top tools | `top.tools`, `totals.tool_calls` |
| `commands` | top shell commands | `top.commands` |
| `languages` | languages and files | `top.languages`, `top.files` |
| `models` | models and versions | `models`, `versions` |
| `rhythm` | hour-of-day chart | `rhythm.chronotype`, `rhythm.hours`, `rhythm.weekdays` |
| `streak` | streak and calendar | `rhythm.longest_streak`, `rhythm.busiest_day` |
| `timeline` | month by month | `rhythm.months` |
| `prompting` | prompt style | `prompting.*`, `top.words`, `top.slash_commands` |
| `trust` | autonomy | `trust.*` |
| `delegation` | subagents | `delegation.*` |
| `moments` | first prompt, longest session | `moments.*` |
| `hits` | top session titles | `moments.greatest_hits` |
| `archetype` | personality reveal | `archetype.name`, `archetype.runner_up` |
| `receipt` | cost receipt | `cost.*` |
| `summary` | final share card | anything; make it a one-line "year in a sentence" |

Example `narrative.json`:

```json
{
  "totals": "That's more time than a season of your favorite show, and 80% of it after dark.",
  "commands": "grep ran 231 times. You weren't lost, you were thorough.",
  "summary": "A year of late nights, long sessions and a lot of TypeScript."
}
```

## Step 5: hand it over

Tell the user, briefly:

1. The path to `wrap-output/wrap.html` and how to open it (double-click, or
   `python3 wrap.py ... --open`). Arrow keys or taps move between cards, **G** shows all
   cards, **P** pauses, and the last card has **Save image** for a shareable PNG.
2. The headline (hours, sessions, archetype) in one line.
3. If `coverage.partial` is `true`, explain that Claude Code deletes transcripts after
   30 days by default. To keep next year's wrap complete, they can add this to
   `~/.claude/settings.json`:
   ```json
   { "cleanupPeriodDays": 400 }
   ```
4. If they want to post it publicly: re-run with `--redact`, or share only the PNG.

## If something goes wrong

- **"no Claude Code transcripts found"**: pass `--claude-dir /path/to/.claude`.
- **0 sessions in range**: the logs are older or newer than the period. Try `--all`.
- **Numbers look off**: read `docs/STATS.md` for exact definitions before "fixing" anything.
  The log format is internal to Claude Code and changes between versions; see
  `docs/CLAUDE_CODE_DATA.md`. If a field moved, fix the parser in `agent_wrap/parse.py`
  rather than patching numbers.
- **Want to try it without real logs**: `python3 scripts/make_demo_data.py demo-data`
  then `python3 wrap.py --claude-dir demo-data --name Demo`.

## Working on the code (contributors)

- `agent_wrap/parse.py`: reads JSONL transcripts and history into plain records
- `agent_wrap/stats.py`: computes every stat (keep `docs/STATS.md` in sync)
- `agent_wrap/pricing.py`: list prices for the cost estimate, with source and date
- `agent_wrap/template.html`: the story page (vanilla HTML/CSS/JS, no build step, no
  network requests). Cards are built in the `// ---------- cards ----------` section with
  helpers such as `eyebrow()`, `mega()`, `tile()`, `tracks()`, `hbars()` and `shape()`;
  colors come from the `.th-*` theme classes. `render.py` inlines the fonts from
  `agent_wrap/assets/fonts/` and the stats JSON.
- `tests/`: run `python3 -m unittest discover -s tests`. They use generated demo data only.

To add a card: compute the number in `stats.py`, document it in `docs/STATS.md`, add the
card with `add("id", "th-theme", html)` in `template.html`, and add its id to
`NARRATIVE_KEYS` in `agent_wrap/__main__.py` and to the table above.
Keep the page dependency-free and offline.
