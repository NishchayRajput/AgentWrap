# Agent Wrap

**A year-in-review for your coding agent.** Agent Wrap turns your local Claude Code logs
into a set of animated story cards, in the style of the year-end music and video recaps:
hours together, tokens, lines changed, top projects and tools, your coding rhythm, streaks,
a personality reveal, a cost receipt and a shareable summary image.

![Agent Wrap in both themes, neon and claude (demo data)](docs/preview.png)

- **Private.** Runs entirely on your machine. Your logs never leave it. The page makes no network requests.
- **Zero install.** Python 3.8+ and nothing else: no pip packages, Node or build step.
- **One file out.** You get a single `wrap.html` (fonts included) you can open, keep or send.
- **Looks the part.** Bold poster-style cards with animated shapes, a radial activity clock, a heatmap,
  a holographic "agent card", a receipt, and circle-wipe transitions. Works on phones and desktops.
- **Two themes.** `neon` (bold and colorful, the default) or `claude` (warm terracotta and cream,
  serif headlines, and Wrappy, our pixel gift-box mascot). `/wrap` asks which one you want.
- **Agent-friendly.** Any coding agent can make your wrap by following [`AGENTS.md`](AGENTS.md),
  and can add personal captions to each card.

> Currently supports **Claude Code**. Support for other agents (Codex, Cursor, Gemini CLI…) is on the roadmap. Contributions welcome.

## Quick start

```bash
git clone https://github.com/NishchayRajput/AgentWrap.git
cd AgentWrap
python3 wrap.py --name "Your Name" --open
```

This writes `wrap-output/wrap.html` and `wrap-output/stats.json`.

### Or let your agent do it

Open this folder in Claude Code and type **`/wrap`**. In any other agent, ask:

> Make my Agent Wrap

The agent follows [`AGENTS.md`](AGENTS.md): it runs the script, reads your stats, writes a
short personal caption for each card (using only your real numbers), and re-renders.

## What's in your wrap

| card | what it shows |
|---|---|
| Time together | active hours, sessions, prompts, active days, time the agent worked on its own |
| Tokens | total tokens with a cache/input/output breakdown, and "novels' worth" written |
| Code | lines added and removed, files edited, commands run |
| Top projects | your top 5 projects by hours, and your favorite branch |
| Top tools | what your agent did most: ran commands, read, edited, searched… |
| Top commands | a terminal-style chart of the programs it ran most |
| Languages | languages by edits, and your most-edited file |
| Models | your model mix and the Claude Code versions you went through |
| Rhythm | a 24-hour chart and your type: Night Owl, Early Bird, Nine-to-Fiver or Evening Hacker |
| Streaks | longest streak, busiest day and a calendar heatmap |
| Time machine | month by month, and your busiest month |
| How you prompt | average prompt length, how often you said please and thanks, top words, favorite slash commands |
| Trust | Autopilot, Co-pilot or Hands on the wheel; how often you stopped the agent or said no |
| Delegation | subagents called, by type |
| Moments | your first prompt of the year, longest session, longest prompt |
| Greatest hits | your top sessions, by their titles |
| Personality | The Architect, Builder, Operator, Scholar, Conductor or Speedrunner |
| Quiz | "Which tool did your agent use most?" and more, answered from your own data |
| Receipt | what your tokens would cost at API list prices |
| Summary | a share card, with **Save image** to export a 1080×1920 PNG |

Cards without data (for example, no subagents) are skipped. Every number is defined in
[`docs/STATS.md`](docs/STATS.md).

**Controls:** tap or click the right side (or press →) to go forward and the left side
(or ←) to go back. Hold to pause, or press **P**. Press **G** to see all cards at once.
On desktop, move your mouse over the personality card to tilt it.

## Options

```text
python3 wrap.py [--year 2026 | --all | --month 2026-11] [--since YYYY-MM-DD] [--until YYYY-MM-DD]
                [--name NAME] [--theme neon|claude] [--redact] [--narrative FILE] [--out DIR] [--claude-dir DIR]
                [--json-only] [--open] [--quiet]
```

| option | |
|---|---|
| `--year`, `--all`, `--month`, `--since`, `--until` | the period to wrap (default: this calendar year) |
| `--name` | the name shown on the cards |
| `--theme` | `neon` (default): bold, colorful posters · `claude`: warm terracotta and cream, serif headlines, and Wrappy the pixel mascot |
| `--redact` | hides project names, file names, branches, prompt text and session titles, for posting publicly |
| `--narrative FILE` | JSON of one-line captions per card (see AGENTS.md) |
| `--claude-dir` | your Claude Code folder, if it isn't `~/.claude` or `$CLAUDE_CONFIG_DIR` |
| `--json-only` | write only `stats.json` |

## ⚠️ Keep a full year of logs

Claude Code **deletes transcripts after 30 days** by default, so your first wrap may only
cover the last month. To make next year's wrap complete, add this to
`~/.claude/settings.json` today:

```json
{ "cleanupPeriodDays": 400 }
```

## Privacy

- `wrap.py` only reads `~/.claude/projects/**/*.jsonl` and `~/.claude/history.jsonl`
  (see [`docs/CLAUDE_CODE_DATA.md`](docs/CLAUDE_CODE_DATA.md)).
- The output contains your project names, session titles, top words and your first prompt
  of the year. It stays in `wrap-output/`, which is git-ignored.
- Before sharing publicly, use `--redact`, or share only the summary image.
- The "Receipt" is an *API-equivalent* estimate at list prices. If you're on a Pro, Max or
  Team plan, you didn't pay it.

## Try it without your own logs

```bash
python3 scripts/make_demo_data.py demo-data
python3 wrap.py --claude-dir demo-data --name Demo --open
```

## Development

```text
wrap.py                     entry point (python3 wrap.py --help)
agent_wrap/parse.py         reads Claude Code JSONL logs
agent_wrap/stats.py         computes every stat (documented in docs/STATS.md)
agent_wrap/pricing.py       model list prices, with source and date
agent_wrap/template.html    the story page: plain HTML/CSS/JS, no dependencies
agent_wrap/assets/fonts/    embedded fonts (Bricolage Grotesque, JetBrains Mono, Fraunces; SIL OFL 1.1)
scripts/make_demo_data.py   generates a fake year of sessions
tests/                      python3 -m unittest discover -s tests
```

Ideas and PRs welcome, especially:

- Adapters for other agents' logs (Codex CLI, Cursor, Gemini CLI, Aider…)
- New cards (keep them grounded in real data, documented in `docs/STATS.md`)
- Translations and accessibility improvements

When Claude Code's log format changes, fix `agent_wrap/parse.py` and add a test.

## Disclaimer

Agent Wrap is an independent community project. It is not affiliated with or endorsed by
Anthropic, Spotify or YouTube. "Claude" and "Claude Code" are trademarks of Anthropic.
Prices in `agent_wrap/pricing.py` come from Anthropic's public pricing page on the date
noted there and may change.

Fonts: [Bricolage Grotesque](https://github.com/ateliertriay/bricolage),
[JetBrains Mono](https://github.com/JetBrains/JetBrainsMono) and
[Fraunces](https://github.com/undercasetype/Fraunces), all under the SIL Open Font
License 1.1 (see `agent_wrap/assets/fonts/`). The `claude` theme is inspired by Claude's warm
palette; it does not use Anthropic's logos or mascot.

## License

Code: MIT. Bundled fonts: SIL Open Font License 1.1.
