"""Put the stats into the single-file HTML template."""

import base64
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATE = os.path.join(HERE, "template.html")
FONTS_DIR = os.path.join(HERE, "assets", "fonts")
PLACEHOLDER = "/*__WRAP_DATA__*/null"
FONTS_PLACEHOLDER = "/*__FONTS__*/"
# (family, file, weight range, style, themes or None for all): embedded so the page works offline.
# Licenses: assets/fonts/OFL-*.txt
FONTS = (
    ("Bricolage Grotesque", "BricolageGrotesque-latin.woff2", "200 800", "normal", None),
    ("JetBrains Mono", "JetBrainsMono-latin.woff2", "100 800", "normal", None),
    ("Fraunces", "Fraunces-latin.woff2", "300 700", "normal", ("claude",)),
    ("Fraunces", "Fraunces-Italic-latin.woff2", "300 700", "italic", ("claude",)),
)
THEMES = ("neon", "claude")


def font_css(theme="neon"):
    rules = []
    for family, fname, weight, style, themes in FONTS:
        if themes and theme not in themes:
            continue
        path = os.path.join(FONTS_DIR, fname)
        if not os.path.isfile(path):
            continue  # fall back to system fonts
        with open(path, "rb") as fh:
            b64 = base64.b64encode(fh.read()).decode("ascii")
        rules.append("@font-face{font-family:\"%s\";src:url(data:font/woff2;base64,%s) format(\"woff2\");"
                     "font-weight:%s;font-style:%s;font-display:block}" % (family, b64, weight, style))
    return "\n".join(rules)


def render(stats, out_path):
    with open(TEMPLATE, "r", encoding="utf-8") as fh:
        html = fh.read()
    if PLACEHOLDER not in html:
        raise RuntimeError("template.html is missing the data placeholder " + PLACEHOLDER)
    payload = json.dumps(stats, ensure_ascii=False, default=str)
    # Keep the JSON from closing the <script> element or opening a comment.
    payload = payload.replace("</", "<\\/").replace("<!--", "<\\!--")
    payload = payload.replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    html = html.replace(FONTS_PLACEHOLDER, font_css(stats.get("theme", "neon")), 1)
    html = html.replace(PLACEHOLDER, payload, 1)
    title = "Agent Wrap " + str(stats.get("label", ""))
    html = html.replace("<title>Agent Wrap</title>", "<title>" + _escape(title) + "</title>", 1)
    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write(html)


def _escape(text):
    return (text.replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))
