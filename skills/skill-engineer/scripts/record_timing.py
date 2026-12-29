#!/usr/bin/env python3
"""Record wall-clock timing and optional token usage for a single eval run.

The per-run ``timing.json`` is the only place duration and usage can live: once
the run finishes those numbers are unrecoverable. Writing it deterministically
makes missing usage explicit (``tokens_source: "unavailable"``) rather than
disguising it as a zero.

Usage:
    python record_timing.py <run-dir> --duration-ms 23332
    python record_timing.py <run-dir> --duration-ms 23332 --total-tokens 84852
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

TOKENS_SOURCE_PROVIDER = "provider"
TOKENS_SOURCE_UNAVAILABLE = "unavailable"


def build_timing(
    duration_ms: int,
    total_tokens: int | None,
    start: str | None,
    end: str | None,
) -> dict:
    """Assemble the timing payload written to timing.json."""
    payload = {
        "duration_ms": duration_ms,
        "total_duration_seconds": round(duration_ms / 1000, 3),
        "total_tokens": total_tokens,
        "tokens_source": TOKENS_SOURCE_PROVIDER if total_tokens is not None else TOKENS_SOURCE_UNAVAILABLE,
        "recorded_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    if start:
        payload["executor_start"] = start
    if end:
        payload["executor_end"] = end
    return payload


def write_timing(run_dir: Path, payload: dict, force: bool = False) -> Path:
    """Write timing.json into run_dir, refusing to overwrite an existing record."""
    target = run_dir / "timing.json"
    if target.exists() and not force:
        raise FileExistsError(
            f"{target} already exists; pass --force to overwrite the recorded timing"
        )
    run_dir.mkdir(parents=True, exist_ok=True)
    with open(target, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    return target


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Record timing.json for one eval run")
    parser.add_argument("run_dir", type=Path, help="Run directory that will hold timing.json")
    parser.add_argument("--duration-ms", type=int, required=True, help="Measured wall-clock duration in milliseconds")
    parser.add_argument("--total-tokens", type=int, default=None, help="Provider-reported token total, when available")
    parser.add_argument("--start", default=None, help="ISO 8601 start timestamp")
    parser.add_argument("--end", default=None, help="ISO 8601 end timestamp")
    parser.add_argument("--force", action="store_true", help="Overwrite an existing timing.json")
    parser.add_argument("--allow-zero", action="store_true", help="Accept a non-positive duration")
    args = parser.parse_args(argv)

    if args.duration_ms <= 0 and not args.allow_zero:
        print(
            f"Refusing to record a non-positive duration ({args.duration_ms} ms): "
            "a zero Time row is not a measurement. Re-measure, or pass --allow-zero "
            "if the run genuinely produced no duration.",
            file=sys.stderr,
        )
        return 2

    if args.total_tokens is not None and args.total_tokens < 0:
        print(f"Refusing to record a negative token total ({args.total_tokens}).", file=sys.stderr)
        return 2

    payload = build_timing(args.duration_ms, args.total_tokens, args.start, args.end)

    try:
        target = write_timing(args.run_dir, payload, force=args.force)
    except FileExistsError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    print(json.dumps({"ok": True, "timing": str(target), **payload}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
