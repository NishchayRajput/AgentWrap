# Where the data comes from

Claude Code keeps everything Agent Wrap needs on your own disk. The format is internal
to Claude Code and **not a stable API**: fields appear, move and disappear between
versions. The parser (`agent_wrap/parse.py`) treats every field as optional and skips
anything it doesn't recognise. These notes describe what it reads, as of Claude Code 2.1.x
(December 2026).

## Locations

| path | what |
|---|---|
| `~/.claude/projects/<encoded cwd>/<session id>.jsonl` | One transcript per session. The folder name is the working directory with `/` replaced by `-`. |
| `~/.claude/projects/<…>/<session id>/subagents/*.jsonl` | Subagent transcripts, in some versions. Otherwise subagent lines are in the main file with `isSidechain: true`. |
| `~/.claude/history.jsonl` | Your prompt history across projects (`display`, `timestamp` in ms, `project`). |
| `~/.claude/settings.json` | `cleanupPeriodDays` controls how long transcripts are kept (default 30). |

`CLAUDE_CONFIG_DIR` moves `~/.claude` elsewhere; `--claude-dir` overrides both.

## Transcript records used

Each line is a JSON object with a `type`.

- **`user`** has `message.content`, either a string (a typed prompt) or a list of blocks
  (`text`, `image`, `tool_result`). It also carries `timestamp`, `sessionId`, `cwd`,
  `gitBranch`, `version` and `isSidechain`, and optionally `isMeta` (injected text),
  `promptSource` (`typed`, `queued`, `system`, …), `origin.kind` (`human`,
  `task-notification`, …), `toolUseResult` (structured tool output, such as
  `structuredPatch` for edits) and `toolDenialKind` (why a tool call was refused).
- **`assistant`** has `message.id`, `message.model`, `message.content` (blocks: `text`,
  `thinking`, `tool_use` with `name` and `input`) and `message.usage`. **One API response is
  split across several lines** (one per content block) that share `message.id`. Agent Wrap
  merges them, so tokens are counted once.
- **`system`** with `subtype: "turn_duration"` and `durationMs`: how long a turn took.
- **`ai-title`** (`aiTitle`), **`custom-title`** (`customTitle`) and **`summary`** (older
  versions) hold session titles.
- **`permission-mode`** (`permissionMode`): the permission mode in effect.

Everything else (file-history snapshots, attachments, request metadata and so on) is ignored.

## Not read

Agent Wrap never reads `~/.claude/settings.json` secrets, credentials, `session-env`,
shell snapshots or file-history backups, and the HTML page makes no network requests.
