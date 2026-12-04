#!/usr/bin/env python3
"""Agent Wrap: a Wrapped-style recap of your year with Claude Code.

Usage:  python3 wrap.py --open            (see --help for options)
"""

import sys

if sys.version_info < (3, 8):
    sys.exit("Agent Wrap needs Python 3.8 or newer.")

from agent_wrap.__main__ import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
