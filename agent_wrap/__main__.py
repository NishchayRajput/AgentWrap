"""Command line: python3 wrap.py [options]  (or python3 -m agent_wrap)."""

import argparse
import json
import os
import sys
import webbrowser
from datetime import date, timedelta

from . import parse, render, stats as stats_mod

NARRATIVE_KEYS = (
    "intro", "totals", "tokens", "code", "projects", "tools", "commands", "languages",
    "models", "rhythm", "streak", "timeline", "prompting", "trust", "delegation",
    "moments", "hits", "archetype", "receipt", "summary",
)


def _parse_date(value):
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise argparse.ArgumentTypeError("expected YYYY-MM-DD, got " + repr(value))


def build_parser():
    p = argparse.ArgumentParser(
        prog="wrap.py",
        description="Build a Wrapped-style recap of your Claude Code year from local logs.")
    when = p.add_mutually_exclusive_group()
    when.add_argument("--year", type=int, help="calendar year to wrap (default: this year)")
    when.add_argument("--all", action="store_true", help="wrap every log on disk")
    when.add_argument("--month", help="wrap one month, e.g. 2026-11")
    p.add_argument("--since", type=_parse_date, help="custom start date YYYY-MM-DD")
    p.add_argument("--until", type=_parse_date, help="custom end date YYYY-MM-DD (inclusive)")
    p.add_argument("--claude-dir", help="Claude Code config dir (default: $CLAUDE_CONFIG_DIR or ~/.claude)")
    p.add_argument("--out", default="wrap-output", help="output folder (default: ./wrap-output)")
    p.add_argument("--name", help="name shown on the cards, e.g. your first name or handle")
    p.add_argument("--redact", action="store_true",
                   help="hide project names, file names, prompts and session titles (for sharing)")
    p.add_argument("--theme", choices=render.THEMES, default="neon",
                   help="look of the cards: neon (bold, colorful) or claude (warm, editorial)")
    p.add_argument("--narrative", help="JSON file of one-line captions per card (written by an agent)")
    p.add_argument("--json-only", action="store_true", help="write stats.json only, no HTML")
    p.add_argument("--open", action="store_true", help="open the wrap in your browser when done")
    p.add_argument("--quiet", action="store_true")
    return p


def resolve_range(args, data):
    today = date.today()
    if args.all:
        stamps = [r["ts"].date() for r in data.responses.values()] + [p["ts"].date() for p in data.prompts]
        start = min(stamps) if stamps else today
        end = max(stamps) if stamps else today
        label = "All time"
    elif args.month:
        y, m = (int(x) for x in args.month.split("-"))
        start = date(y, m, 1)
        end = date(y + (m // 12), m % 12 + 1, 1) - timedelta(days=1)
        label = start.strftime("%B %Y")
    else:
        year = args.year or today.year
        start, end = date(year, 1, 1), date(year, 12, 31)
        label = str(year)
    if args.since:
        start = args.since
    if args.until:
        end = args.until
    if args.since or args.until:
        label = "{} to {}".format(start.isoformat(), end.isoformat()) if not args.year else label
    if end < start:
        raise SystemExit("error: the end date is before the start date")
    return start, end, label


def load_narrative(path):
    with open(path, "r", encoding="utf-8") as fh:
        raw = json.load(fh)
    if not isinstance(raw, dict):
        raise SystemExit("error: --narrative must be a JSON object of card id -> caption")
    out = {}
    for k, v in raw.items():
        if k in NARRATIVE_KEYS and isinstance(v, str) and v.strip():
            out[k] = v.strip()[:220]
    unknown = sorted(set(raw) - set(NARRATIVE_KEYS))
    if unknown:
        print("note: ignoring unknown narrative keys: " + ", ".join(unknown), file=sys.stderr)
    return out


def main(argv=None):
    args = build_parser().parse_args(argv)
    say = (lambda *a: None) if args.quiet else (lambda *a: print(*a, file=sys.stderr))

    cdir = parse.claude_dir(args.claude_dir)
    if not os.path.isdir(os.path.join(cdir, "projects")):
        raise SystemExit("error: no Claude Code transcripts found in {}/projects\n"
                         "Use --claude-dir to point at your Claude Code folder.".format(cdir))
    say("Reading Claude Code logs from " + cdir + " ...")
    data = parse.load(cdir)
    start, end, label = resolve_range(args, data)
    result = stats_mod.compute(data, start, end, label, name=args.name)
    if args.redact:
        result = stats_mod.redact(result)
    if args.narrative:
        result["narrative"] = load_narrative(args.narrative)
    result["theme"] = args.theme

    os.makedirs(args.out, exist_ok=True)
    json_path = os.path.join(args.out, "stats.json")
    with open(json_path, "w", encoding="utf-8") as fh:
        json.dump(result, fh, indent=2, ensure_ascii=False, default=str)

    t = result["totals"]
    say("")
    say("  {} · {} sessions · {} prompts · {} active hours · {} projects".format(
        label, t["sessions"], t["prompts"], t["active_hours"], t["projects"]))
    say("  {:,} tokens · ~${:,.2f} API-equivalent · archetype: {}".format(
        result["tokens"]["total"], result["cost"]["total"], result["archetype"]["name"]))
    cov = result["coverage"]
    if cov["partial"]:
        say("\n  Heads up: your logs only go back to {}. Claude Code deletes transcripts after 30 days\n"
            "  by default; set \"cleanupPeriodDays\": 400 in ~/.claude/settings.json to keep a full year."
            .format(cov["earliest"]))
    if t["sessions"] == 0:
        say("\n  No sessions found in this date range. Try --all to see everything on disk.")

    say("\n  stats: " + json_path)
    if not args.json_only:
        html_path = os.path.join(args.out, "wrap.html")
        render.render(result, html_path)
        say("  wrap:  " + html_path)
        if args.open:
            webbrowser.open("file://" + os.path.abspath(html_path))
    return 0


if __name__ == "__main__":
    sys.exit(main())
