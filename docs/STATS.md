# How every number is calculated

This is the "receipt" for the wrap. Every number in `stats.json` and on the cards comes
from your local Claude Code logs, as described here. Code: `agent_wrap/stats.py`.

**Period.** A record counts when its timestamp, in your computer's local time zone, falls
between `range.start` and `range.end` (both inclusive). The default is the current calendar year.

**Coverage.** `coverage.earliest` is the oldest record on disk. Claude Code deletes
transcripts older than `cleanupPeriodDays` (30 by default), so a yearly wrap often covers
less than a year. `coverage.partial` is true when the logs start more than 7 days after
the period starts.

## Totals (`totals`)

| field | definition |
|---|---|
| `sessions` | Transcripts (`<session id>.jsonl`) with at least one main-thread message in the period. Subagent-only transcripts are not counted. |
| `prompts` | Messages you typed (or queued, or accepted from a suggestion). Excludes tool results, slash-command output, system reminders, task notifications and "[Request interrupted by user]". |
| `active_hours` | For each session, the sum of the gaps between consecutive messages that are **10 minutes or shorter**. Longer pauses are treated as breaks and not counted. Summed over all sessions. |
| `agent_hours` | Sum of Claude Code's own `turn_duration` records: how long the agent worked after each prompt. Empty on older Claude Code versions. |
| `active_days` | Calendar days with at least one prompt or session start. |
| `responses` | Distinct API responses (de-duplicated by message id, because Claude Code writes one line per content block). |
| `tool_calls` | Tool calls made by the agent (all tools, including MCP tools). |
| `commands_run` | Calls to the `Bash` tool. |
| `files_edited` | Distinct file paths passed to Edit, Write, MultiEdit or NotebookEdit. |
| `files_read` | Distinct file paths passed to Read. |
| `lines_added` / `lines_removed` | `+` and `-` lines in the diffs (`structuredPatch`) that Claude Code recorded for edit tools; for a newly created file, its line count. Rejected edits are excluded. |
| `web_lookups` | WebSearch and WebFetch tool calls plus server-side web search and fetch requests. |
| `projects` | Distinct project folders (Git worktrees under `.claude/worktrees/` count as their main project). |

## Tokens (`tokens`)

Summed from the `usage` block of each distinct response:
`input` (uncached input), `cache_write` (5-minute and 1-hour cache writes),
`cache_read`, `output` and `thinking` (the part of output spent thinking, when logged).
`total` = input + cache writes + cache reads + output.
`cache_hit_rate` = cache reads ÷ (input + cache reads + cache writes).

## Cost (`cost`)

An **API-equivalent estimate**: what those tokens would cost at Claude API list prices
(`agent_wrap/pricing.py`, with its source URL and date). Cache writes are priced by TTL,
Haiku 5.5's long-prompt tier and fast mode are applied when logged, and web searches cost
$10 per 1,000. Pro, Max and Team subscribers do not pay this. Responses from unknown
models are counted in `unpriced_responses` and left out of the total.

## Top lists (`top`)

- `projects`: ranked by active hours; also sessions and prompts per project.
- `tools`: tool-call counts. MCP tools are grouped per server as `MCP: <server>`.
- `commands`: program names in Bash commands. A command line is split on `&&`, `||`,
  `;`, `|` and newlines; heredoc bodies, variable assignments, `sudo`/`env`/`time`, and shell
  keywords (`cd`, `for`, `if`, …) are skipped. Each program counts at most once per call.
- `files`: most-edited files by number of edit-tool calls.
- `languages`: edit-tool calls grouped by file extension.
- `branches`: Git branches, by number of sessions they appeared in (`HEAD` ignored).
- `slash_commands`: entries in `~/.claude/history.jsonl` that start with `/`.
- `skills`: calls to the Skill tool, by skill name.
- `words`: most frequent words of 4+ letters in your prompts, minus common English words.

## Rhythm (`rhythm`)

- `hours` / `weekdays`: prompts per local hour (0 to 23) and per weekday (Monday first).
- `chronotype`: the hour with the most prompts in a 3-hour moving window decides the label:
  Night Owl (10pm to 4am), Early Bird (5 to 8am), Nine-to-Fiver (9am to 4pm), Evening Hacker (5 to 9pm).
- `longest_streak`: the longest run of consecutive active days.
- `busiest_day`: the day with the most prompts.
- `calendar`: prompts per day for every day of the period (the heatmap).
- `months`: prompts, sessions (by start date), active hours, output tokens and cost per month.

## Prompting (`prompting`)

`avg_words` and `median_words` per prompt; `please`, `thanks` and `sorry` are word counts
(including pls, thx and ty); `questions_pct` is the share of prompts ending in "?";
`images` counts prompts with a pasted image.

## Trust (`trust`)

- `permission_modes`: sessions that used each permission mode (`default`, `auto`,
  `acceptEdits`, `plan`, `bypassPermissions`). A session can use several.
- `autonomy_pct`: the share of sessions that used auto, accept-edits or bypass mode.
  The card label is Autopilot (60% or more), Co-pilot (25 to 60%) or Hands on the wheel (under 25%).
- `interrupts`: times you stopped the agent mid-turn.
- `denials`: tool calls that were refused, by kind (`user-rejected`, `permission-rule`,
  `automode-blocked`, …); `user_denials` counts only the ones you refused yourself.
- `tool_errors`: tool calls that returned an error (not refusals).

## Delegation (`delegation`)

Calls to the Agent/Task tool (`subagent_calls`, by `subagent_type`), and responses and
tokens recorded on subagent "sidechains".

## Moments (`moments`)

`first_prompt` (first prompt in the period), `longest_prompt` (by word count),
`longest_session` (by active time), `biggest_session` (by tokens) and `greatest_hits`
(the top 5 sessions by active time that have a title). Titles are Claude Code's
auto-generated session titles, or the name you gave with `/rename`.

## Archetype (`archetype`)

Each personality gets a score from your tool mix, compared with a typical share:

| archetype | score |
|---|---|
| The Architect | (Read, Grep, Glob, plan and ask tools) share ÷ 0.35 + share of sessions in plan mode |
| The Builder | (Edit, Write, MultiEdit, NotebookEdit) share ÷ 0.22 |
| The Operator | (Bash and background-job tools) share ÷ 0.45 |
| The Scholar | (WebSearch, WebFetch) share ÷ 0.06 |
| The Conductor | (Agent, Task) share ÷ 0.04 + subagent share of responses |
| The Speedrunner | (14 − average prompt words) ÷ 14 + 0.6 × autonomous session share − 0.5 × interrupts per prompt |

The highest score wins; the second is shown as the runner-up. All scores are in `stats.json`.

## Redaction (`--redact`)

Replaces project names with "Project A, B, …", reduces file names to their extension, and
removes branches, top words, prompt text and session titles. Counts and charts are kept.
