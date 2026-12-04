"""Read Claude Code's local logs into plain Python records.

Claude Code writes one JSONL transcript per session under
``<claude dir>/projects/<encoded project path>/<session id>.jsonl`` (subagent
transcripts may sit in subfolders), and a prompt history at
``<claude dir>/history.jsonl``. The format is internal and changes between
versions, so every field read here is optional and unknown records are skipped.
See docs/CLAUDE_CODE_DATA.md for the fields we rely on.
"""

import json
import os
from datetime import datetime, timezone

INTERRUPT_MARKER = "[Request interrupted by user"
# User-role text that Claude Code injects itself; never counted as a prompt.
SYSTEM_TEXT_PREFIXES = (
    "<command-name>", "<command-message>", "<command-args>", "<local-command-",
    "<system-reminder>", "<task-notification>", "<bash-input>", "<bash-stdout>",
    "<bash-stderr>", "<user-memory-input>", "Caveat:", "[Image",
)
HUMAN_PROMPT_SOURCES = {None, "typed", "queued", "suggestion_accepted", "pasted"}


def claude_dir(override=None):
    if override:
        return os.path.abspath(os.path.expanduser(override))
    env = os.environ.get("CLAUDE_CONFIG_DIR")
    if env:
        return os.path.abspath(os.path.expanduser(env))
    return os.path.join(os.path.expanduser("~"), ".claude")


def parse_ts(value):
    """ISO-8601 string or epoch milliseconds -> aware local datetime."""
    if value is None:
        return None
    try:
        if isinstance(value, (int, float)):
            dt = datetime.fromtimestamp(value / 1000.0, tz=timezone.utc)
        else:
            s = str(value).strip().replace("Z", "+00:00")
            # Python 3.8-3.10 only accept 3 or 6 fractional digits.
            if "." in s:
                head, rest = s.split(".", 1)
                frac = ""
                i = 0
                while i < len(rest) and rest[i].isdigit():
                    frac += rest[i]
                    i += 1
                frac = (frac + "000000")[:6]
                s = head + "." + frac + rest[i:]
            dt = datetime.fromisoformat(s)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone()
    except (ValueError, OverflowError, OSError):
        return None


def _text_of(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for block in content:
            if isinstance(block, dict) and block.get("type") == "text":
                parts.append(block.get("text") or "")
        return "\n".join(parts)
    return ""


def _has_tool_result(content):
    return isinstance(content, list) and any(
        isinstance(b, dict) and b.get("type") == "tool_result" for b in content)


def _has_image(content):
    return isinstance(content, list) and any(
        isinstance(b, dict) and b.get("type") == "image" for b in content)


def project_root(cwd):
    """Collapse worktrees and return (root path, display name)."""
    if not cwd:
        return ("unknown", "unknown")
    path = cwd.rstrip("/\\")
    for marker in ("/.claude/worktrees/", "\\.claude\\worktrees\\"):
        if marker in path:
            path = path.split(marker)[0]
    name = os.path.basename(path) or path
    return (path, name)


class Data:
    """Everything the stats step needs, already de-duplicated."""

    def __init__(self):
        self.sessions = {}      # session id -> dict
        self.prompts = []       # human prompts
        self.responses = {}     # message id -> response dict (merged across lines)
        self.tool_results = []  # dicts with tool_use_id, result, denial
        self.interrupts = []    # timestamps
        self.turns = []         # (ts, session, duration_ms) from turn_duration records
        self.permission_modes = []  # (session, mode)
        self.history = []       # entries of history.jsonl
        self.files_read = 0
        self.lines_skipped = 0
        self.versions = []      # (ts, version)

    def session(self, sid):
        s = self.sessions.get(sid)
        if s is None:
            s = {"id": sid, "events": [], "cwd": None, "title": None,
                 "custom_title": None, "branches": set(), "sidechain_only": True,
                 "entrypoint": None}
            self.sessions[sid] = s
        return s


def _merge_usage(target, usage):
    """Lines of one streamed message repeat its usage; keep the largest values."""
    if not isinstance(usage, dict):
        return
    cc = usage.get("cache_creation") or {}
    values = {
        "input": usage.get("input_tokens") or 0,
        "output": usage.get("output_tokens") or 0,
        "cache_read": usage.get("cache_read_input_tokens") or 0,
        "cache_write": usage.get("cache_creation_input_tokens") or 0,
        "cache_write_5m": cc.get("ephemeral_5m_input_tokens") or 0,
        "cache_write_1h": cc.get("ephemeral_1h_input_tokens") or 0,
        "thinking": (usage.get("output_tokens_details") or {}).get("thinking_tokens") or 0,
        "web_search_requests": (usage.get("server_tool_use") or {}).get("web_search_requests") or 0,
        "web_fetch_requests": (usage.get("server_tool_use") or {}).get("web_fetch_requests") or 0,
    }
    for k, v in values.items():
        if isinstance(v, (int, float)) and v > target.get(k, 0):
            target[k] = v
    if usage.get("speed"):
        target["speed"] = usage.get("speed")


def _finish_usage(u):
    # Older logs have no 5m/1h split: count every cache write as 5-minute.
    split = u.get("cache_write_5m", 0) + u.get("cache_write_1h", 0)
    if u.get("cache_write", 0) > split:
        u["cache_write_5m"] = u.get("cache_write_5m", 0) + u["cache_write"] - split


def read_transcripts(cdir, data):
    projects = os.path.join(cdir, "projects")
    if not os.path.isdir(projects):
        return
    seen_prompt_uuids = set()
    seen_tool_results = set()
    for root, _dirs, files in os.walk(projects):
        for fname in files:
            if not fname.endswith(".jsonl"):
                continue
            path = os.path.join(root, fname)
            in_subagent_dir = os.sep + "subagents" + os.sep in path
            data.files_read += 1
            try:
                fh = open(path, "r", encoding="utf-8", errors="replace")
            except OSError:
                continue
            with fh:
                for line in fh:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        rec = json.loads(line)
                    except ValueError:
                        data.lines_skipped += 1
                        continue
                    if isinstance(rec, dict):
                        _read_record(rec, data, in_subagent_dir,
                                     seen_prompt_uuids, seen_tool_results)
    for r in data.responses.values():
        _finish_usage(r["usage"])


def _read_record(rec, data, in_subagent_dir, seen_prompt_uuids, seen_tool_results):
    rtype = rec.get("type")
    sid = rec.get("sessionId") or rec.get("session_id")

    if rtype in ("ai-title", "summary", "custom-title"):
        if sid:
            s = data.session(sid)
            if rtype == "ai-title" and rec.get("aiTitle"):
                s["title"] = rec["aiTitle"]
            elif rtype == "custom-title" and rec.get("customTitle"):
                s["custom_title"] = rec["customTitle"]
            elif rtype == "summary" and rec.get("summary") and not s["title"]:
                s["title"] = rec["summary"]
        return
    if rtype == "permission-mode" and sid and rec.get("permissionMode"):
        data.permission_modes.append((sid, rec["permissionMode"]))
        return
    if rtype == "system":
        if rec.get("subtype") == "turn_duration" and rec.get("durationMs"):
            ts = parse_ts(rec.get("timestamp"))
            if ts and sid:
                data.turns.append((ts, sid, rec.get("durationMs")))
        return
    if rtype not in ("user", "assistant"):
        return

    ts = parse_ts(rec.get("timestamp"))
    if ts is None or not sid:
        return
    sidechain = bool(rec.get("isSidechain")) or in_subagent_dir
    s = data.session(sid)
    s["events"].append(ts)
    if not sidechain:
        s["sidechain_only"] = False
        if rec.get("cwd") and not s["cwd"]:
            s["cwd"] = rec["cwd"]
        if rec.get("entrypoint") and not s["entrypoint"]:
            s["entrypoint"] = rec["entrypoint"]
    branch = rec.get("gitBranch")
    if branch and branch != "HEAD":
        s["branches"].add(branch)
    if rec.get("version"):
        data.versions.append((ts, rec["version"]))

    msg = rec.get("message") or {}

    if rtype == "assistant":
        mid = msg.get("id") or rec.get("requestId") or rec.get("uuid")
        model = msg.get("model")
        if not mid or model == "<synthetic>":
            return
        r = data.responses.get(mid)
        if r is None:
            r = {"id": mid, "ts": ts, "session": sid, "model": model,
                 "sidechain": sidechain, "usage": {}, "tools": {}, "text_chars": 0,
                 "cwd": rec.get("cwd")}
            data.responses[mid] = r
        _merge_usage(r["usage"], msg.get("usage"))
        content = msg.get("content")
        if isinstance(content, list):
            for block in content:
                if not isinstance(block, dict):
                    continue
                if block.get("type") == "tool_use" and block.get("id"):
                    r["tools"][block["id"]] = {"name": block.get("name") or "?",
                                               "input": block.get("input") or {}}
                elif block.get("type") == "text":
                    r["text_chars"] += len(block.get("text") or "")
        return

    # user record
    content = msg.get("content")
    if _has_tool_result(content):
        for block in content:
            if not isinstance(block, dict) or block.get("type") != "tool_result":
                continue
            tuid = block.get("tool_use_id")
            if not tuid or tuid in seen_tool_results:
                continue
            seen_tool_results.add(tuid)
            data.tool_results.append({
                "tool_use_id": tuid,
                "ts": ts,
                "is_error": bool(block.get("is_error")),
                "result": rec.get("toolUseResult"),
                "denial": rec.get("toolDenialKind"),
            })
        return

    text = _text_of(content)
    if text.startswith(INTERRUPT_MARKER):
        data.interrupts.append(ts)
        return
    if sidechain or rec.get("isMeta"):
        return
    if rec.get("promptSource") not in HUMAN_PROMPT_SOURCES:
        return
    origin = rec.get("origin")
    if isinstance(origin, dict) and origin.get("kind") not in (None, "human"):
        return
    stripped = text.lstrip()
    if not stripped and not _has_image(content):
        return
    if stripped.startswith(SYSTEM_TEXT_PREFIXES):
        return
    uid = rec.get("uuid")
    if uid:
        if uid in seen_prompt_uuids:
            return
        seen_prompt_uuids.add(uid)
    data.prompts.append({"ts": ts, "session": sid, "text": text,
                         "has_image": _has_image(content), "cwd": rec.get("cwd")})


def read_history(cdir, data):
    path = os.path.join(cdir, "history.jsonl")
    if not os.path.isfile(path):
        return
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            if not isinstance(rec, dict):
                continue
            ts = parse_ts(rec.get("timestamp"))
            display = rec.get("display")
            if ts and isinstance(display, str):
                data.history.append({"ts": ts, "display": display,
                                     "project": rec.get("project")})


def load(cdir):
    data = Data()
    read_transcripts(cdir, data)
    read_history(cdir, data)
    return data
