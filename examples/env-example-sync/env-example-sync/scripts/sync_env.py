#!/usr/bin/env python3
"""Compare .env and .env.example key names without ever printing secret values."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

KEY_RE = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=")


def extract_keys(path: Path) -> set[str]:
    keys: set[str] = set()
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        match = KEY_RE.match(line)
        if match:
            keys.add(match.group(1))
    return keys


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Compare .env and .env.example keys safely (redacted).")
    parser.add_argument("--env", type=Path, required=True, help="Path to local .env file")
    parser.add_argument("--example", type=Path, required=True, help="Path to .env.example file")
    args = parser.parse_args(argv)

    if not args.env.is_file() or not args.example.is_file():
        print(json.dumps({"error": "Input file not found", "redacted": True}), file=sys.stderr)
        return 2

    env_keys = extract_keys(args.env)
    example_keys = extract_keys(args.example)
    missing = sorted(env_keys - example_keys)
    extra = sorted(example_keys - env_keys)
    in_sync = not missing and not extra

    payload = {
        "redacted": True,
        "in_sync": in_sync,
        "env_key_count": len(env_keys),
        "example_key_count": len(example_keys),
        "missing_in_example": missing,
        "extra_in_example": extra,
    }
    print(json.dumps(payload, indent=2))
    return 0 if in_sync else 1


if __name__ == "__main__":
    raise SystemExit(main())
