#!/usr/bin/env python3
"""Compatibility entry point - delegates to src/ai_cli_framework/main.py."""

import sys
from pathlib import Path

# Add src to path so imports work
src_dir = Path(__file__).parent / "src"
sys.path.insert(0, str(src_dir))

from ai_cli_framework.main import main as ai_cli_main

if __name__ == "__main__":
    sys.exit(ai_cli_main())
