"""Run with:  python3 -m unittest discover -s tests

Uses generated demo data only; never reads your real ~/.claude folder.
"""

import importlib.util
import json
import os
import shutil
import sys
import tempfile
import unittest
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from agent_wrap import parse, pricing, render, stats  # noqa: E402
from agent_wrap.__main__ import main  # noqa: E402


def load_demo_module():
    spec = importlib.util.spec_from_file_location(
        "make_demo_data", os.path.join(ROOT, "scripts", "make_demo_data.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class WrapTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="agent-wrap-test-")
        cls.claude = os.path.join(cls.tmp, "claude")
        load_demo_module().main(cls.claude)
        cls.data = parse.load(cls.claude)
        cls.stats = stats.compute(cls.data, date(2026, 1, 1), date(2026, 12, 31), "2026", name="Test")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_totals_are_positive(self):
        t = self.stats["totals"]
        for key in ("sessions", "prompts", "active_hours", "tool_calls", "lines_added", "projects"):
            self.assertGreater(t[key], 0, key)
        self.assertEqual(t["projects"], 5)

    def test_tokens_add_up(self):
        tk = self.stats["tokens"]
        self.assertEqual(tk["total"], tk["input"] + tk["output"] + tk["cache_read"] + tk["cache_write"])

    def test_cost_matches_parts(self):
        c = self.stats["cost"]
        self.assertAlmostEqual(sum(c["by_kind"].values()), c["total"], delta=0.05)
        self.assertAlmostEqual(sum(m["cost"] for m in c["by_model"]), c["total"], delta=0.05)
        self.assertEqual(c["unpriced_responses"], 0)

    def test_streamed_lines_are_merged(self):
        path = os.path.join(self.tmp, "dup", "projects", "-x")
        os.makedirs(path)
        line = {"type": "assistant", "sessionId": "s1", "timestamp": "2026-03-01T10:00:00.123Z",
                "cwd": "/x", "message": {"id": "msg_1", "model": "claude-opus-5-5",
                                         "content": [{"type": "text", "text": "hi"}],
                                         "usage": {"input_tokens": 10, "output_tokens": 100}}}
        with open(os.path.join(path, "s1.jsonl"), "w") as fh:
            fh.write(json.dumps(line) + "\n")
            line["message"]["content"] = [{"type": "tool_use", "id": "t1", "name": "Bash",
                                           "input": {"command": "ls"}}]
            fh.write(json.dumps(line) + "\n")
        d = parse.load(os.path.join(self.tmp, "dup"))
        s = stats.compute(d, date(2026, 1, 1), date(2026, 12, 31), "2026")
        self.assertEqual(s["tokens"]["output"], 100)
        self.assertEqual(s["totals"]["responses"], 1)
        self.assertEqual(s["totals"]["commands_run"], 1)

    def test_prompts_exclude_injected_text(self):
        for p in self.data.prompts:
            self.assertFalse(p["text"].startswith("[Request interrupted"))
            self.assertFalse(p["text"].startswith("<"))

    def test_redact_hides_names(self):
        red = json.dumps(stats.redact(self.stats))
        for name in ("pixel-garden", "api-gateway", "dotfiles", "Header.tsx"):
            self.assertNotIn(name, red)
        self.assertIn('"redacted": true', red)

    def test_render_embeds_data(self):
        out = os.path.join(self.tmp, "wrap.html")
        render.render(self.stats, out)
        with open(out, encoding="utf-8") as fh:
            html = fh.read()
        self.assertNotIn(render.PLACEHOLDER, html)
        self.assertIn('"label": "2026"', html)
        self.assertNotIn("</script><", html.split("const WRAP = ")[1].split(";</script>")[0])

    def test_cli(self):
        out = os.path.join(self.tmp, "cli-out")
        self.assertEqual(main(["--claude-dir", self.claude, "--year", "2026", "--out", out, "--quiet"]), 0)
        self.assertTrue(os.path.isfile(os.path.join(out, "wrap.html")))
        with open(os.path.join(out, "stats.json")) as fh:
            self.assertEqual(json.load(fh)["label"], "2026")


class HelpersTest(unittest.TestCase):
    def test_command_names(self):
        f = stats._first_word_commands
        self.assertEqual(f("cd app && FOO=1 npm test | tail -5"), ["npm", "tail"])
        self.assertEqual(f("cat > a.py <<'EOF'\nimport os\nfor x in y: pass\nEOF\npython3 a.py"), ["cat", "python3"])
        self.assertEqual(f("for f in *.py; do echo $f; done"), ["echo"])
        self.assertEqual(f("sudo docker compose up -d"), ["docker"])

    def test_model_names(self):
        n = pricing.normalize_model
        self.assertEqual(n("claude-opus-5-5"), "claude-opus-5-5")
        self.assertEqual(n("claude-opus-5-5[1m]"), "claude-opus-5-5")
        self.assertEqual(n("claude-sonnet-4-5-20250929"), "claude-sonnet-4-5")
        self.assertEqual(n("us.anthropic.claude-haiku-4-5-20251001-v1:0"), "claude-haiku-4-5")
        self.assertEqual(n("claude-opus-4-20250514"), "claude-opus-4")
        self.assertEqual(n("claude-3-5-sonnet-20241022"), "claude-3-5-sonnet")
        self.assertIsNone(n("gpt-5"))

    def test_price(self):
        usage = {"input": 1_000_000, "output": 1_000_000}
        self.assertAlmostEqual(pricing.cost_of("claude-opus-5-5", usage), 24.0)
        self.assertAlmostEqual(pricing.cost_of("claude-opus-5-5", usage, "fast"), 48.0)
        self.assertAlmostEqual(pricing.cost_of("claude-sonnet-5-5", {"cache_read": 1_000_000}), 0.10)

    def test_timestamps(self):
        self.assertIsNotNone(parse.parse_ts("2026-12-04T18:12:37.840Z"))
        self.assertIsNotNone(parse.parse_ts("2026-12-04T18:12:37.8401234Z"))
        self.assertIsNotNone(parse.parse_ts(1796408227741))
        self.assertIsNone(parse.parse_ts("not a date"))


if __name__ == "__main__":
    unittest.main()
