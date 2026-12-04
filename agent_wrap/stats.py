"""Turn parsed Claude Code logs into the numbers shown on the wrap cards.

Every number here is defined in docs/STATS.md; keep the two in sync.
"""

import os
import re
import statistics
from collections import Counter, defaultdict
from datetime import date, timedelta

from . import pricing
from .parse import project_root

IDLE_GAP_SECONDS = 10 * 60  # a pause longer than this ends an "active" stretch
EDIT_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
READ_TOOLS = {"Read", "Grep", "Glob", "LS"}
SHELL_TOOLS = {"Bash", "BashOutput", "KillShell", "KillBash", "TaskStop", "Monitor"}
WEB_TOOLS = {"WebSearch", "WebFetch"}
AGENT_TOOLS = {"Agent", "Task"}
PLAN_TOOLS = {"EnterPlanMode", "ExitPlanMode", "AskUserQuestion", "TodoWrite", "TaskCreate"}

LANGUAGES = {
    ".py": "Python", ".ipynb": "Python", ".js": "JavaScript", ".mjs": "JavaScript",
    ".cjs": "JavaScript", ".jsx": "JavaScript", ".ts": "TypeScript", ".tsx": "TypeScript",
    ".go": "Go", ".rs": "Rust", ".java": "Java", ".kt": "Kotlin", ".kts": "Kotlin",
    ".swift": "Swift", ".rb": "Ruby", ".php": "PHP", ".cs": "C#", ".c": "C", ".h": "C",
    ".cpp": "C++", ".cc": "C++", ".hpp": "C++", ".scala": "Scala", ".dart": "Dart",
    ".lua": "Lua", ".r": "R", ".jl": "Julia", ".ex": "Elixir", ".exs": "Elixir",
    ".erl": "Erlang", ".hs": "Haskell", ".clj": "Clojure", ".zig": "Zig", ".sol": "Solidity",
    ".vue": "Vue", ".svelte": "Svelte", ".html": "HTML", ".htm": "HTML", ".css": "CSS",
    ".scss": "CSS", ".sass": "CSS", ".less": "CSS", ".sql": "SQL", ".sh": "Shell",
    ".bash": "Shell", ".zsh": "Shell", ".fish": "Shell", ".ps1": "PowerShell",
    ".md": "Markdown", ".mdx": "Markdown", ".rst": "Docs", ".txt": "Text",
    ".json": "JSON", ".yaml": "YAML", ".yml": "YAML", ".toml": "TOML", ".xml": "XML",
    ".tf": "Terraform", ".proto": "Protobuf", ".graphql": "GraphQL", ".gql": "GraphQL",
    "dockerfile": "Docker", "makefile": "Make",
}

STOPWORDS = set("""
a about above after again against all also am an and any are aren as at be because been
before being below between both but by can cannot could did didn do does doesn doing don
down during each few for from further had has have having he her here hers him his how i
if in into is isn it its itself just let me more most my myself no nor not now of off on
once only or other our ours out over own same she should so some such than that the their
theirs them then there these they this those through to too under until up very was we
were what when where which while who whom why will with would you your yours yourself
yes okay ok please thanks thank want need make like get got use using can't i'm it's
let's don't also one two new now see sure right well know think going way just still
there's that's what's dont im ive youre also could would should able lets
""".split())

ARCHETYPES = {
    "architect": ("The Architect",
                  "Plans first, builds second. You and your agent read, asked and mapped before touching code."),
    "builder": ("The Builder",
                "Ship it. Your agent spent the year writing, rewriting and refactoring code with you."),
    "operator": ("The Operator",
                 "Terminal-native. You and your agent lived in the shell: run, read, fix, repeat."),
    "scholar": ("The Scholar",
                "Curious by default. You kept sending your agent out to the web to learn something new."),
    "conductor": ("The Conductor",
                  "You orchestrate. Subagents did the legwork while you kept the big picture."),
    "speedrunner": ("The Speedrunner",
                    "Short prompts, full trust, no hesitation. You let the agent run."),
}


def _pct(part, whole):
    return round(100.0 * part / whole, 1) if whole else 0.0


_HEREDOC = re.compile(r"<<-?\s*['\"]?([A-Za-z_][A-Za-z0-9_]*)['\"]?")
SHELL_KEYWORDS = {"cd", "true", "false", "then", "do", "done", "fi", "else", "elif", "esac",
                  "for", "while", "until", "if", "case", "in", "function", "return", "local",
                  "export", "set", "unset", "source", ".", "exit", "break", "continue", "wait"}


def _strip_heredocs(command):
    """Drop heredoc bodies so their lines are not mistaken for commands."""
    out = []
    terminator = None
    for line in (command or "").split("\n"):
        if terminator is not None:
            if line.strip() == terminator:
                terminator = None
            continue
        out.append(line)
        m = _HEREDOC.search(line)
        if m:
            terminator = m.group(1)
    return "\n".join(out)


def _first_word_commands(command):
    """Program names used in a shell command line (deduplicated, in order)."""
    names = []
    for segment in re.split(r"&&|\|\||;|\||\n", _strip_heredocs(command)):
        tokens = segment.strip().split()
        while tokens and (re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", tokens[0])
                          or tokens[0] in ("sudo", "time", "nohup", "env", "exec", "(", "{", "!",
                                            "do", "then", "else", "elif", "if", "while", "until")):
            tokens = tokens[1:]
        if not tokens:
            continue
        prog = tokens[0].strip("()'\"{}")
        if not prog or prog.startswith(("-", "$", "#", "<", ">")):
            continue
        prog = os.path.basename(prog)
        if prog in SHELL_KEYWORDS:
            continue
        if not re.match(r"^[A-Za-z0-9_.+\-]+$", prog):
            continue
        if prog not in names:
            names.append(prog)
    return names


def _language(path):
    base = os.path.basename(path or "").lower()
    if base in LANGUAGES:
        return LANGUAGES[base]
    ext = os.path.splitext(base)[1]
    return LANGUAGES.get(ext, "Other")


def _tool_group(name):
    if name.startswith("mcp__"):
        parts = name.split("__")
        server = parts[1] if len(parts) > 1 else "mcp"
        server = re.sub(r"^(claude_ai_|plugin_[^_]+_)", "", server)
        return "MCP: " + server
    return name


def _active_seconds(times):
    times = sorted(times)
    total = 0.0
    for a, b in zip(times, times[1:]):
        gap = (b - a).total_seconds()
        if 0 < gap <= IDLE_GAP_SECONDS:
            total += gap
    return total


def _streaks(days):
    """Longest run of consecutive dates in a set: (length, start, end)."""
    best = (0, None, None)
    for d in sorted(days):
        if d - timedelta(days=1) in days:
            continue
        end = d
        while end + timedelta(days=1) in days:
            end += timedelta(days=1)
        length = (end - d).days + 1
        if length > best[0]:
            best = (length, d, end)
    return best


def _day_label(dt):
    return dt.strftime("%b ") + str(dt.day)


def _clip(text, n=180):
    text = re.sub(r"\s+", " ", text or "").strip()
    return text if len(text) <= n else text[: n - 1].rstrip() + "…"


def _patch_counts(result):
    added = removed = 0
    if not isinstance(result, dict):
        return added, removed
    patch = result.get("structuredPatch")
    if isinstance(patch, list) and patch:
        for hunk in patch:
            for line in (hunk or {}).get("lines") or []:
                if isinstance(line, str):
                    if line.startswith("+"):
                        added += 1
                    elif line.startswith("-"):
                        removed += 1
    elif result.get("type") == "create" and isinstance(result.get("content"), str):
        added = result["content"].count("\n") + 1
    return added, removed


def compute(data, start, end, label, name=None):
    def in_range(ts):
        return ts is not None and start <= ts.date() <= end

    # ---------- responses: tokens, models, tools ----------
    usage_keys = ("input", "output", "cache_read", "cache_write_5m", "cache_write_1h",
                  "thinking", "web_search_requests", "web_fetch_requests")
    tokens = Counter()
    by_model = defaultdict(lambda: {"responses": 0, "output": 0, "tokens": 0, "cost": 0.0})
    by_month_cost = Counter()
    by_month_out = Counter()
    session_tokens = Counter()
    sidechain_responses = 0
    sidechain_tokens = 0
    unpriced = 0
    cost_total = 0.0
    cost_kinds = Counter()
    tool_uses = {}  # tool_use_id -> (name, input, ts, session)
    tool_counts = Counter()

    for r in data.responses.values():
        if not in_range(r["ts"]):
            continue
        u = r["usage"]
        for k in usage_keys:
            tokens[k] += u.get(k, 0)
        total = (u.get("input", 0) + u.get("output", 0) + u.get("cache_read", 0)
                 + u.get("cache_write_5m", 0) + u.get("cache_write_1h", 0))
        model = pricing.display_name(r["model"])
        m = by_model[model]
        m["responses"] += 1
        m["output"] += u.get("output", 0)
        m["tokens"] += total
        parts = pricing.cost_parts(r["model"], u, u.get("speed"))
        month = r["ts"].strftime("%Y-%m")
        if parts is None:
            unpriced += 1
        else:
            c = sum(parts.values())
            for kind, dollars in parts.items():
                cost_kinds[kind] += dollars
            m["cost"] += c
            cost_total += c
            by_month_cost[month] += c
        by_month_out[month] += u.get("output", 0)
        session_tokens[r["session"]] += total
        if r["sidechain"]:
            sidechain_responses += 1
            sidechain_tokens += total
        for tuid, tool in r["tools"].items():
            tool_uses[tuid] = (tool["name"], tool["input"], r["ts"], r["session"])
            tool_counts[_tool_group(tool["name"])] += 1

    # ---------- tool details ----------
    commands = Counter()
    bash_calls = 0
    files_edited = Counter()
    lang_edits = Counter()
    files_read = set()
    skills = Counter()
    subagent_types = Counter()
    web_queries = 0
    for tuid, (tname, tinput, _ts, _sid) in tool_uses.items():
        if not isinstance(tinput, dict):
            continue
        if tname == "Bash":
            bash_calls += 1
            for prog in _first_word_commands(tinput.get("command")):
                commands[prog] += 1
        elif tname in EDIT_TOOLS:
            path = tinput.get("file_path") or tinput.get("notebook_path")
            if path:
                files_edited[path] += 1
                lang_edits[_language(path)] += 1
        elif tname == "Read" and tinput.get("file_path"):
            files_read.add(tinput["file_path"])
        elif tname == "Skill" and tinput.get("skill"):
            skills[tinput["skill"]] += 1
        elif tname in AGENT_TOOLS:
            subagent_types[tinput.get("subagent_type") or "general-purpose"] += 1
        elif tname in WEB_TOOLS:
            web_queries += 1

    lines_added = lines_removed = 0
    denials = Counter()
    tool_errors = 0
    for tr in data.tool_results:
        info = tool_uses.get(tr["tool_use_id"])
        if info is None:
            continue
        if tr["denial"]:
            denials[tr["denial"]] += 1
        elif tr["is_error"]:
            tool_errors += 1
        if info[0] in EDIT_TOOLS and not tr["denial"]:
            a, d = _patch_counts(tr["result"])
            lines_added += a
            lines_removed += d

    # ---------- prompts & rhythm ----------
    prompts = [p for p in data.prompts if in_range(p["ts"])]
    prompts.sort(key=lambda p: p["ts"])
    hours = [0] * 24
    weekdays = [0] * 7
    per_day = Counter()
    per_month_prompts = Counter()
    word_counts = []
    please = thanks = sorry = questions = images = 0
    words = Counter()
    for p in prompts:
        ts = p["ts"]
        hours[ts.hour] += 1
        weekdays[ts.weekday()] += 1
        per_day[ts.date()] += 1
        per_month_prompts[ts.strftime("%Y-%m")] += 1
        text = p["text"] or ""
        low = text.lower()
        wc = len(text.split())
        word_counts.append(wc)
        please += len(re.findall(r"\bplease\b|\bpls\b|\bplz\b", low))
        thanks += len(re.findall(r"\bthanks?\b|\bthank you\b|\bthx\b|\bty\b", low))
        sorry += len(re.findall(r"\bsorry\b|\bmy bad\b", low))
        if text.rstrip().endswith("?"):
            questions += 1
        if p["has_image"]:
            images += 1
        for w in re.findall(r"[a-z][a-z'\-]{3,}", low):
            w = w.strip("'-")
            if w not in STOPWORDS and len(w) <= 20:
                words[w] += 1

    # ---------- sessions ----------
    sessions = []
    for s in data.sessions.values():
        if s["sidechain_only"]:
            continue
        evs = [t for t in s["events"] if in_range(t)]
        if not evs:
            continue
        root, pname = project_root(s["cwd"])
        sessions.append({
            "id": s["id"], "start": min(evs), "end": max(evs),
            "active": _active_seconds(evs), "project": pname, "project_path": root,
            "title": s["custom_title"] or s["title"], "branches": s["branches"],
            "tokens": session_tokens.get(s["id"], 0),
        })
    sess_prompts = Counter(p["session"] for p in prompts)
    for s in sessions:
        s["prompts"] = sess_prompts.get(s["id"], 0)

    active_total = sum(s["active"] for s in sessions)
    agent_ms = sum(ms for ts, _sid, ms in data.turns if in_range(ts))

    projects = defaultdict(lambda: {"active": 0.0, "sessions": 0, "prompts": 0, "tokens": 0})
    branches = Counter()
    per_month_sessions = Counter()
    per_month_active = Counter()
    for s in sessions:
        pr = projects[s["project"]]
        pr["active"] += s["active"]
        pr["sessions"] += 1
        pr["prompts"] += s["prompts"]
        pr["tokens"] += s["tokens"]
        for b in s["branches"]:
            branches[b] += 1
        per_month_sessions[s["start"].strftime("%Y-%m")] += 1
        per_month_active[s["start"].strftime("%Y-%m")] += s["active"]

    # ---------- calendar & streaks ----------
    active_days = set(per_day)
    for s in sessions:
        active_days.add(s["start"].date())
    longest = _streaks(active_days)
    busiest = per_day.most_common(1)[0] if per_day else None

    months = []
    d = date(start.year, start.month, 1)
    while d <= end:
        key = d.strftime("%Y-%m")
        months.append({
            "month": key, "label": d.strftime("%b"),
            "prompts": per_month_prompts.get(key, 0),
            "sessions": per_month_sessions.get(key, 0),
            "hours": round(per_month_active.get(key, 0) / 3600.0, 1),
            "output_tokens": by_month_out.get(key, 0),
            "cost": round(by_month_cost.get(key, 0.0), 2),
        })
        d = date(d.year + (d.month // 12), d.month % 12 + 1, 1)

    calendar = []
    day = start
    while day <= end:
        calendar.append(per_day.get(day, 0))
        day += timedelta(days=1)

    # ---------- chronotype ----------
    bins = {"night": (list(range(22, 24)) + list(range(0, 5)), "Night Owl",
                      "Your best ideas showed up after 10pm."),
            "early": (list(range(5, 9)), "Early Bird",
                      "You and your agent were shipping before breakfast."),
            "day": (list(range(9, 17)), "Nine-to-Fiver",
                    "Steady daytime builder. Office hours, every hour."),
            "evening": (list(range(17, 22)), "Evening Hacker",
                        "Day job done, now the real work starts.")}
    chrono = None
    if prompts:
        # Peak of a 3-hour moving window, so one odd late night does not decide it.
        smooth = [hours[(h - 1) % 24] + hours[h] + hours[(h + 1) % 24] for h in range(24)]
        peak = max(range(24), key=lambda h: (smooth[h], hours[h]))
        key = next(k for k, (hs, _, _) in bins.items() if peak in hs)
        chrono = {"key": key, "label": bins[key][1], "blurb": bins[key][2], "peak_hour": peak}

    # ---------- trust ----------
    session_ids = {s["id"] for s in sessions}
    mode_sessions = defaultdict(set)
    for sid, mode in data.permission_modes:
        if sid in session_ids:
            mode_sessions[mode].add(sid)
    modes = {m: len(v) for m, v in mode_sessions.items()}
    interrupts = sum(1 for t in data.interrupts if in_range(t))
    user_denials = sum(v for k, v in denials.items() if "user" in k or k == "rejected")

    # ---------- slash commands ----------
    slash = Counter()
    hist = [h for h in data.history if in_range(h["ts"])]
    for h in hist:
        disp = h["display"].strip()
        if disp.startswith("/") and len(disp) > 1:
            cmd = disp.split()[0]
            if re.match(r"^/[A-Za-z0-9:_\-]+$", cmd):
                slash[cmd] += 1

    # ---------- versions ----------
    versions = sorted((ts, v) for ts, v in data.versions if in_range(ts))
    version_info = None
    if versions:
        version_info = {"first": versions[0][1], "last": versions[-1][1],
                        "distinct": len({v for _, v in versions})}

    # ---------- archetype ----------
    total_tools = sum(tool_counts.values()) or 1

    def share(names):
        return sum(tool_counts.get(n, 0) for n in names) / total_tools

    avg_words = statistics.mean(word_counts) if word_counts else 0
    auto_sessions = len(mode_sessions.get("auto", set()) | mode_sessions.get("bypassPermissions", set())
                        | mode_sessions.get("acceptEdits", set()))
    plan_sessions = len(mode_sessions.get("plan", set()))
    n_sessions = len(sessions) or 1
    scores = {
        "architect": share(READ_TOOLS | PLAN_TOOLS) / 0.35 + plan_sessions / n_sessions,
        "builder": share(EDIT_TOOLS) / 0.22,
        "operator": share(SHELL_TOOLS) / 0.45,
        "scholar": share(WEB_TOOLS) / 0.06,
        "conductor": share(AGENT_TOOLS) / 0.04 + (sidechain_responses / max(1, len(data.responses))) ,
        "speedrunner": max(0.0, (14 - avg_words) / 14) + 0.6 * auto_sessions / n_sessions
                       - 0.5 * (interrupts / max(1, len(prompts))),
    }
    arche_key = max(scores, key=scores.get) if tool_counts else "builder"
    ranked = sorted(scores, key=scores.get, reverse=True)
    archetype = {"key": arche_key, "name": ARCHETYPES[arche_key][0],
                 "blurb": ARCHETYPES[arche_key][1],
                 "runner_up": ARCHETYPES[ranked[1]][0] if len(ranked) > 1 else None,
                 "scores": {k: round(v, 2) for k, v in scores.items()}}

    # ---------- moments ----------
    def session_card(s):
        return {"title": s["title"] or "Untitled session", "project": s["project"],
                "date": _day_label(s["start"]),
                "hours": round(s["active"] / 3600.0, 1), "prompts": s["prompts"],
                "tokens": s["tokens"]}

    longest_session = max(sessions, key=lambda s: s["active"]) if sessions else None
    biggest_session = max(sessions, key=lambda s: s["tokens"]) if sessions else None
    hits = sorted([s for s in sessions if s["title"]], key=lambda s: s["active"], reverse=True)[:5]
    first_prompt = prompts[0] if prompts else None
    longest_prompt = max(prompts, key=lambda p: len(p["text"].split())) if prompts else None

    # ---------- coverage ----------
    all_ts = [r["ts"] for r in data.responses.values()] + [p["ts"] for p in data.prompts]
    earliest = min(all_ts) if all_ts else None
    latest = max(all_ts) if all_ts else None
    partial = bool(earliest and earliest.date() > start + timedelta(days=7))

    top_projects = sorted(projects.items(), key=lambda kv: kv[1]["active"], reverse=True)[:5]

    stats = {
        "schema": 1,
        "label": label,
        "name": name,
        "range": {"start": start.isoformat(), "end": end.isoformat()},
        "coverage": {
            "earliest": earliest.date().isoformat() if earliest else None,
            "latest": latest.date().isoformat() if latest else None,
            "partial": partial,
            "transcript_files": data.files_read,
        },
        "totals": {
            "sessions": len(sessions),
            "prompts": len(prompts),
            "active_hours": round(active_total / 3600.0, 1),
            "agent_hours": round(agent_ms / 3_600_000.0, 1),
            "active_days": len(active_days),
            "responses": sum(1 for r in data.responses.values() if in_range(r["ts"])),
            "tool_calls": sum(tool_counts.values()),
            "commands_run": bash_calls,
            "files_edited": len(files_edited),
            "files_read": len(files_read),
            "lines_added": lines_added,
            "lines_removed": lines_removed,
            "web_lookups": web_queries + tokens["web_search_requests"] + tokens["web_fetch_requests"],
            "projects": len(projects),
        },
        "tokens": {
            "input": tokens["input"],
            "output": tokens["output"],
            "cache_read": tokens["cache_read"],
            "cache_write": tokens["cache_write_5m"] + tokens["cache_write_1h"],
            "thinking": tokens["thinking"],
            "total": tokens["input"] + tokens["output"] + tokens["cache_read"]
                     + tokens["cache_write_5m"] + tokens["cache_write_1h"],
            "cache_hit_rate": _pct(tokens["cache_read"], tokens["input"] + tokens["cache_read"]
                                   + tokens["cache_write_5m"] + tokens["cache_write_1h"]),
        },
        "cost": {
            "total": round(cost_total, 2),
            "unpriced_responses": unpriced,
            "by_kind": {k: round(cost_kinds.get(k, 0.0), 2)
                        for k in ("input", "cache_write", "cache_read", "output", "web_search")},
            "source": pricing.PRICING_SOURCE,
            "as_of": pricing.PRICING_AS_OF,
            "by_model": [
                {"model": k, "cost": round(v["cost"], 2)}
                for k, v in sorted(by_model.items(), key=lambda kv: kv[1]["cost"], reverse=True)
            ],
        },
        "models": [
            {"model": k, "responses": v["responses"], "output_tokens": v["output"],
             "share": _pct(v["responses"], sum(x["responses"] for x in by_model.values()))}
            for k, v in sorted(by_model.items(), key=lambda kv: kv[1]["responses"], reverse=True)
        ],
        "top": {
            "projects": [{"name": k, "hours": round(v["active"] / 3600.0, 1),
                          "sessions": v["sessions"], "prompts": v["prompts"]}
                         for k, v in top_projects],
            "tools": [{"name": k, "count": v} for k, v in tool_counts.most_common(8)],
            "commands": [{"name": k, "count": v} for k, v in commands.most_common(8)],
            "files": [{"path": k, "name": os.path.basename(k),
                       "dir": os.path.basename(os.path.dirname(k)), "edits": v}
                      for k, v in files_edited.most_common(5)],
            "languages": [{"name": k, "edits": v, "share": _pct(v, sum(lang_edits.values()))}
                          for k, v in lang_edits.most_common(6)],
            "branches": [{"name": k, "sessions": v} for k, v in branches.most_common(5)],
            "slash_commands": [{"name": k, "count": v} for k, v in slash.most_common(6)],
            "skills": [{"name": k, "count": v} for k, v in skills.most_common(5)],
            "words": [{"word": k, "count": v} for k, v in words.most_common(10)],
        },
        "rhythm": {
            "hours": hours,
            "weekdays": weekdays,
            "chronotype": chrono,
            "busiest_day": {"date": busiest[0].isoformat(), "prompts": busiest[1]} if busiest else None,
            "longest_streak": {"days": longest[0],
                               "start": longest[1].isoformat() if longest[1] else None,
                               "end": longest[2].isoformat() if longest[2] else None},
            "calendar": calendar,
            "months": months,
        },
        "prompting": {
            "avg_words": round(avg_words, 1),
            "median_words": statistics.median(word_counts) if word_counts else 0,
            "please": please, "thanks": thanks, "sorry": sorry,
            "questions_pct": _pct(questions, len(prompts)),
            "images": images,
        },
        "trust": {
            "permission_modes": modes,
            "interrupts": interrupts,
            "denials": dict(denials),
            "user_denials": user_denials,
            "tool_errors": tool_errors,
            "autonomy_pct": _pct(auto_sessions, len(sessions)),
        },
        "delegation": {
            "subagent_calls": sum(subagent_types.values()),
            "subagent_types": [{"name": k, "count": v} for k, v in subagent_types.most_common(5)],
            "sidechain_responses": sidechain_responses,
            "sidechain_tokens": sidechain_tokens,
        },
        "moments": {
            "first_prompt": {"date": _day_label(first_prompt["ts"]) + first_prompt["ts"].strftime(", %H:%M"),
                             "text": _clip(first_prompt["text"]),
                             "project": project_root(first_prompt["cwd"])[1]} if first_prompt else None,
            "longest_prompt": {"words": len(longest_prompt["text"].split()),
                               "text": _clip(longest_prompt["text"], 140)} if longest_prompt else None,
            "longest_session": session_card(longest_session) if longest_session else None,
            "biggest_session": session_card(biggest_session) if biggest_session else None,
            "greatest_hits": [session_card(s) for s in hits],
        },
        "versions": version_info,
        "archetype": archetype,
    }
    return stats


def redact(stats):
    """Remove anything that could identify private work, for public sharing."""
    import copy
    s = copy.deepcopy(stats)
    for i, p in enumerate(s["top"]["projects"], 1):
        p["name"] = "Project " + chr(64 + i)
    s["top"]["files"] = [{"path": "", "name": os.path.splitext(f["name"])[1] or "file",
                          "dir": "", "edits": f["edits"]} for f in s["top"]["files"]]
    s["top"]["branches"] = []
    s["top"]["words"] = []
    m = s["moments"]
    if m.get("first_prompt"):
        m["first_prompt"]["text"] = "(hidden)"
        m["first_prompt"]["project"] = "(hidden)"
    if m.get("longest_prompt"):
        m["longest_prompt"]["text"] = "(hidden)"
    for key in ("longest_session", "biggest_session"):
        if m.get(key):
            m[key]["title"] = "(hidden)"
            m[key]["project"] = "(hidden)"
    m["greatest_hits"] = []
    s["redacted"] = True
    return s
