"""Claude API list prices, used to estimate an "API-equivalent" cost.

Source: https://platform.claude.com/docs/en/about-claude/pricing (fetched 2026-12-04).
All values are USD per million tokens. Claude Code subscribers (Pro/Max/Team)
do not pay these rates; the wrap labels the number as "API-equivalent value".

Each entry: (display name, input, cache_write_5m, cache_write_1h, cache_read, output)
"""

import re

PRICING_SOURCE = "https://platform.claude.com/docs/en/about-claude/pricing"
PRICING_AS_OF = "2026-12-04"

WEB_SEARCH_PER_REQUEST = 10.0 / 1000  # $10 per 1,000 searches

MODELS = {
    "claude-fable-5-2":   ("Fable 5.2",   8.00, 10.00, 16.00, 0.20, 40.00),
    "claude-mythos-5-2":  ("Mythos 5.2",  8.00, 10.00, 16.00, 0.20, 40.00),
    "claude-fable-5-1":   ("Fable 5.1",  10.00, 12.50, 20.00, 0.25, 50.00),
    "claude-mythos-5-1":  ("Mythos 5.1", 10.00, 12.50, 20.00, 0.25, 50.00),
    "claude-fable-5":     ("Fable 5",    10.00, 12.50, 20.00, 1.00, 50.00),
    "claude-mythos-5":    ("Mythos 5",   10.00, 12.50, 20.00, 1.00, 50.00),
    "claude-opus-5-5":    ("Opus 5.5",    4.00,  5.00,  8.00, 0.20, 20.00),
    "claude-opus-5":      ("Opus 5",      5.00,  6.25, 10.00, 0.50, 25.00),
    "claude-opus-4-8":    ("Opus 4.8",    5.00,  6.25, 10.00, 0.50, 25.00),
    "claude-opus-4-7":    ("Opus 4.7",    5.00,  6.25, 10.00, 0.50, 25.00),
    "claude-opus-4-6":    ("Opus 4.6",    5.00,  6.25, 10.00, 0.50, 25.00),
    "claude-opus-4-5":    ("Opus 4.5",    5.00,  6.25, 10.00, 0.50, 25.00),
    "claude-opus-4-1":    ("Opus 4.1",   15.00, 18.75, 30.00, 1.50, 75.00),
    "claude-opus-4":      ("Opus 4",     15.00, 18.75, 30.00, 1.50, 75.00),
    "claude-sonnet-5-5":  ("Sonnet 5.5",  2.00,  2.50,  4.00, 0.10, 10.00),
    "claude-sonnet-5":    ("Sonnet 5",    2.00,  2.50,  4.00, 0.20, 10.00),
    "claude-sonnet-4-6":  ("Sonnet 4.6",  3.00,  3.75,  6.00, 0.30, 15.00),
    "claude-sonnet-4-5":  ("Sonnet 4.5",  3.00,  3.75,  6.00, 0.30, 15.00),
    "claude-sonnet-4":    ("Sonnet 4",    3.00,  3.75,  6.00, 0.30, 15.00),
    "claude-haiku-5-5":   ("Haiku 5.5",   0.10, 0.125,  0.20, 0.01,  0.50),
    "claude-haiku-4-5":   ("Haiku 4.5",   1.00,  1.25,  2.00, 0.10,  5.00),
    # Legacy models, no longer on the pricing page: last published list prices.
    "claude-3-7-sonnet":  ("Sonnet 3.7",  3.00,  3.75,  6.00, 0.30, 15.00),
    "claude-3-5-sonnet":  ("Sonnet 3.5",  3.00,  3.75,  6.00, 0.30, 15.00),
    "claude-3-5-haiku":   ("Haiku 3.5",   0.80,  1.00,  1.60, 0.08,  4.00),
    "claude-3-opus":      ("Opus 3",     15.00, 18.75, 30.00, 1.50, 75.00),
    "claude-3-haiku":     ("Haiku 3",     0.25,  0.30,  0.50, 0.03,  1.25),
}

# Haiku 5.5 charges more when a request's prompt is over 100K tokens.
LONG_PROMPT_TIERS = {
    "claude-haiku-5-5": (100_000, ("Haiku 5.5", 0.50, 0.625, 1.00, 0.05, 2.50)),
}

# Fast mode list prices (input, output); caching multipliers apply on top.
FAST_MODE = {
    "claude-fable-5-2": (16.00, 80.00),
    "claude-mythos-5-2": (16.00, 80.00),
    "claude-opus-5-5": (8.00, 40.00),
    "claude-opus-5": (10.00, 50.00),
}

_DATE_SUFFIX = re.compile(r"[-@]\d{8}$")
_VERSION_SUFFIX = re.compile(r"-v\d+(:\d+)?$")


def normalize_model(model_id):
    """Map any provider spelling of a model id to a key of MODELS (or None)."""
    if not model_id or not isinstance(model_id, str):
        return None
    m = model_id.strip().lower()
    for prefix in ("global.anthropic.", "us.anthropic.", "eu.anthropic.",
                   "apac.anthropic.", "anthropic."):
        if m.startswith(prefix):
            m = m[len(prefix):]
    m = m.split("[")[0]  # e.g. "claude-opus-5-5[1m]"
    m = _VERSION_SUFFIX.sub("", m)
    m = _DATE_SUFFIX.sub("", m)
    m = re.sub(r"-fast$", "", m)
    if m in MODELS:
        return m
    # Longest known key that prefixes the id ("claude-opus-4-0" -> "claude-opus-4").
    best = None
    for key in MODELS:
        if m.startswith(key + "-") or m == key:
            if best is None or len(key) > len(best):
                best = key
    return best


def display_name(model_id):
    key = normalize_model(model_id)
    if key:
        return MODELS[key][0]
    return model_id or "unknown"


def cost_parts(model_id, usage, speed=None):
    """Estimated USD for one API response, split by token kind; None if the model is unknown."""
    key = normalize_model(model_id)
    if key is None:
        return None
    row = MODELS[key]
    inp = usage.get("input", 0)
    cw5 = usage.get("cache_write_5m", 0)
    cw1h = usage.get("cache_write_1h", 0)
    cr = usage.get("cache_read", 0)
    out = usage.get("output", 0)

    tier = LONG_PROMPT_TIERS.get(key)
    if tier and inp + cw5 + cw1h + cr > tier[0]:
        row = tier[1]
    _, p_in, p_w5, p_w1h, p_cr, p_out = row

    if speed == "fast" and key in FAST_MODE:
        f_in, f_out = FAST_MODE[key]
        scale = f_in / p_in
        p_in, p_w5, p_w1h, p_cr, p_out = f_in, p_w5 * scale, p_w1h * scale, p_cr * scale, f_out

    m = 1_000_000.0
    return {
        "input": inp * p_in / m,
        "cache_write": (cw5 * p_w5 + cw1h * p_w1h) / m,
        "cache_read": cr * p_cr / m,
        "output": out * p_out / m,
        "web_search": usage.get("web_search_requests", 0) * WEB_SEARCH_PER_REQUEST,
    }


def cost_of(model_id, usage, speed=None):
    parts = cost_parts(model_id, usage, speed)
    return None if parts is None else sum(parts.values())
