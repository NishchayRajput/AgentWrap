#!/usr/bin/env python3
"""Write a fake Claude Code folder with a year of made-up sessions.

Used to try Agent Wrap without real logs, to test changes, and to make
screenshots that contain nobody's private work:

    python3 scripts/make_demo_data.py demo-data
    python3 wrap.py --claude-dir demo-data --year 2026 --name Demo --open
"""

import json
import os
import random
import sys
import uuid
from datetime import datetime, timedelta, timezone

PROJECTS = ["pixel-garden", "api-gateway", "dotfiles", "ml-notebooks", "landing-page"]
TITLES = [
    "Fix flaky auth tests", "Add dark mode toggle", "Refactor payment service",
    "Set up CI pipeline", "Debug memory leak in worker", "Write migration for users table",
    "Build onboarding flow", "Speed up image uploads", "Port scripts to TypeScript",
    "Add rate limiting", "Clean up README", "Investigate slow queries",
]
PROMPTS = [
    "can you fix the failing test in auth?", "please add a dark mode toggle to the header",
    "why is this endpoint slow?", "refactor this into smaller functions please",
    "write tests for the payment service", "set up github actions for lint and test",
    "what does this error mean?", "add pagination to the users list",
    "thanks! now update the docs", "let's ship it, commit with a good message",
    "explain how the cache layer works", "make the upload progress bar smoother",
]
FILES = ["src/app.ts", "src/auth/login.ts", "src/components/Header.tsx", "api/server.py",
         "api/models.py", "README.md", "styles/main.css", "scripts/deploy.sh", "go/main.go"]
COMMANDS = ["npm test", "git status", "git diff", "pytest -q", "npm run build",
            "ls -la", "grep -rn TODO src", "docker compose up -d", "go test ./...", "cargo check"]
TOOLS = ["Bash"] * 9 + ["Read"] * 6 + ["Edit"] * 5 + ["Write"] * 2 + ["Grep"] * 3 + \
        ["WebSearch", "WebFetch", "Agent", "TodoWrite", "mcp__github__create_pull_request"]
MODELS = ["claude-opus-5-5"] * 6 + ["claude-sonnet-5-5"] * 3 + ["claude-haiku-5-5"]


def iso(dt):
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def main(out):
    rng = random.Random(2026)
    projects_dir = os.path.join(out, "projects")
    os.makedirs(projects_dir, exist_ok=True)
    history = []
    day = datetime(2026, 1, 3, tzinfo=timezone.utc)
    while day.year == 2026 and day.month <= 11:
        busy = 0.35 + 0.5 * (day.month / 12.0)
        if rng.random() < busy:
            for _ in range(rng.choice([1, 1, 1, 2, 3])):
                write_session(rng, projects_dir, history, day)
        day += timedelta(days=1)
    with open(os.path.join(out, "history.jsonl"), "w") as fh:
        for h in history:
            fh.write(json.dumps(h) + "\n")
    print("demo data written to " + out)


def write_session(rng, projects_dir, history, day):
    project = rng.choice(PROJECTS)
    cwd = "/home/demo/code/" + project
    sid = str(uuid.UUID(int=rng.getrandbits(128)))
    hour = rng.choice([9, 10, 11, 14, 15, 16, 21, 22, 23, 0])
    t = day.replace(hour=hour, minute=rng.randint(0, 59))
    folder = os.path.join(projects_dir, cwd.replace("/", "-"))
    os.makedirs(folder, exist_ok=True)
    model = rng.choice(MODELS)
    mode = rng.choice(["default", "default", "auto", "acceptEdits", "plan"])
    lines = [{"type": "permission-mode", "permissionMode": mode, "sessionId": sid}]
    base = {"sessionId": sid, "cwd": cwd, "gitBranch": rng.choice(["main", "main", "feature/ui", "fix/tests"]),
            "version": "2.1.%d" % (200 + day.timetuple().tm_yday // 3), "isSidechain": False}
    for turn in range(rng.randint(2, 9)):
        prompt = rng.choice(PROMPTS)
        if rng.random() < 0.08:
            prompt = "/" + rng.choice(["model", "usage", "compact", "review", "init"])
            history.append({"display": prompt, "timestamp": int(t.timestamp() * 1000),
                            "project": cwd, "sessionId": sid})
            continue
        lines.append(dict(base, type="user", uuid=str(uuid.UUID(int=rng.getrandbits(128))),
                          timestamp=iso(t), promptSource="typed",
                          message={"role": "user", "content": prompt}))
        history.append({"display": prompt, "timestamp": int(t.timestamp() * 1000),
                        "project": cwd, "sessionId": sid})
        turn_start = t
        for _step in range(rng.randint(1, 7)):
            t += timedelta(seconds=rng.randint(4, 70))
            tool = rng.choice(TOOLS)
            tid = "toolu_" + uuid.UUID(int=rng.getrandbits(128)).hex[:20]
            tinput, result = tool_input(rng, tool)
            mid = "msg_" + uuid.UUID(int=rng.getrandbits(128)).hex[:20]
            usage = {"input_tokens": rng.randint(2, 40), "output_tokens": rng.randint(80, 1600),
                     "cache_read_input_tokens": rng.randint(20000, 120000),
                     "cache_creation_input_tokens": rng.randint(200, 6000),
                     "cache_creation": {"ephemeral_5m_input_tokens": 0, "ephemeral_1h_input_tokens": 0},
                     "server_tool_use": {"web_search_requests": 1 if tool == "WebSearch" else 0}}
            usage["cache_creation"]["ephemeral_1h_input_tokens"] = usage["cache_creation_input_tokens"]
            lines.append(dict(base, type="assistant", timestamp=iso(t), requestId="req_" + mid,
                              message={"id": mid, "model": model, "role": "assistant",
                                       "content": [{"type": "tool_use", "id": tid, "name": tool, "input": tinput}],
                                       "usage": usage}))
            t += timedelta(seconds=rng.randint(1, 20))
            denied = rng.random() < 0.03
            rec = dict(base, type="user", timestamp=iso(t),
                       message={"role": "user", "content": [{"type": "tool_result", "tool_use_id": tid,
                                                             "content": "ok", "is_error": denied}]},
                       toolUseResult=result)
            if denied:
                rec["toolDenialKind"] = "user-rejected"
            lines.append(rec)
        if rng.random() < 0.06:
            lines.append(dict(base, type="user", timestamp=iso(t),
                              message={"role": "user", "content": "[Request interrupted by user]"}))
        lines.append(dict(base, type="system", subtype="turn_duration", timestamp=iso(t),
                          durationMs=int((t - turn_start).total_seconds() * 1000)))
        t += timedelta(minutes=rng.randint(1, 8))
    lines.append({"type": "ai-title", "aiTitle": rng.choice(TITLES), "sessionId": sid})
    with open(os.path.join(folder, sid + ".jsonl"), "w") as fh:
        for rec in lines:
            fh.write(json.dumps(rec) + "\n")


def tool_input(rng, tool):
    if tool == "Bash":
        return {"command": rng.choice(COMMANDS)}, {"stdout": "", "stderr": "", "interrupted": False}
    if tool in ("Edit", "Write"):
        path = "/home/demo/code/" + rng.choice(FILES)
        added, removed = rng.randint(1, 60), rng.randint(0, 25)
        lines = [" ctx"] + ["-old"] * removed + ["+new"] * added + [" ctx"]
        return ({"file_path": path},
                {"filePath": path, "structuredPatch": [{"oldStart": 1, "newStart": 1, "lines": lines}]})
    if tool == "Read":
        return {"file_path": "/home/demo/code/" + rng.choice(FILES)}, {"type": "text"}
    if tool == "Agent":
        return {"subagent_type": rng.choice(["Explore", "general-purpose", "Plan"]),
                "prompt": "look around"}, {}
    if tool == "WebSearch":
        return {"query": "how to"}, {}
    return {}, {}


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "demo-data")
