#!/usr/bin/env python3
"""Thin wrapper: delegates to scripts/aet_core.py (AET 2.0)."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))
from aet_core import PluginSchemaValidator, PREFIX, main_cli

validate = PluginSchemaValidator.validate
if __name__ == "__main__":
    raise SystemExit(main_cli(["validate-agent-plugin", *sys.argv[1:]]))
