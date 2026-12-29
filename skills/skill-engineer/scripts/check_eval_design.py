#!/usr/bin/env python3
"""Static quality check for a behavior-eval iteration directory.

Reads ``eval_metadata.json`` plus each run's ``grading.json`` / ``timing.json``
and reports whether the eval design can actually support an effectiveness
conclusion. It answers the question a pass-rate table cannot: *would this
design have detected a difference if one existed?*

Usage:
    python check_eval_design.py <iteration-dir> [--json] [--min-density 6]
        [--min-discriminating-ratio 0.34] [--min-runs 3] [--discriminating-gap 0.5]

Exit codes: 0 no high/medium findings, 1 medium findings only, 2 any high finding.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

VALID_KINDS = ("artifact", "content", "capability")
DEFAULT_MIN_DENSITY = 6
DEFAULT_MIN_DISCRIMINATING_RATIO = 0.34
DEFAULT_MIN_RUNS = 3
DEFAULT_DISCRIMINATING_GAP = 0.5


def _load_json(path: Path):
    """Return parsed JSON, or None when missing/unreadable/malformed."""
    try:
        with open(path, encoding="utf-8-sig") as handle:
            return json.load(handle)
    except (OSError, UnicodeError, json.JSONDecodeError):
        return None


def _discover_runs(config_dir: Path) -> list[tuple[int, Path]]:
    """Locate numbered runs, falling back to a grading.json directly in the config dir."""
    runs: list[tuple[int, Path]] = []
    for candidate in sorted(config_dir.glob("run-*")):
        tail = candidate.name[len("run-"):]
        if tail.isdigit():
            runs.append((int(tail), candidate))
    if not runs and (config_dir / "grading.json").exists():
        runs = [(1, config_dir)]
    return runs


def _discover_configs(eval_dir: Path) -> dict[str, list[tuple[int, Path]]]:
    """Map configuration name -> numbered run directories."""
    configs: dict[str, list[tuple[int, Path]]] = {}
    if not eval_dir.is_dir():
        return configs
    for child in sorted(eval_dir.iterdir()):
        if not child.is_dir():
            continue
        runs = _discover_runs(child)
        if runs:
            configs[child.name] = runs
    return configs


def _assertion_specs(meta: dict | None, configs: dict[str, list[tuple[int, Path]]]) -> list[dict]:
    """Collect assertion specs from eval metadata, falling back to grading files."""
    specs: list[dict] = []
    for item in (meta or {}).get("expectations") or []:
        if isinstance(item, dict):
            specs.append(
                {
                    "text": item.get("text") or item.get("assertion") or "",
                    "kind": item.get("kind"),
                    "judged_by": item.get("judged_by"),
                }
            )
        elif isinstance(item, str):
            specs.append({"text": item, "kind": None, "judged_by": None})

    if specs:
        return specs

    seen: dict[str, dict] = {}
    for runs in configs.values():
        for _number, run_dir in runs:
            grading = _load_json(run_dir / "grading.json") or {}
            for exp in grading.get("expectations", []):
                text = exp.get("text")
                if text and text not in seen:
                    seen[text] = {
                        "text": text,
                        "kind": exp.get("kind"),
                        "judged_by": exp.get("judged_by"),
                    }
    return list(seen.values())


def _pass_table(configs: dict[str, list[tuple[int, Path]]]) -> dict[str, dict[str, list[bool]]]:
    """Map assertion text -> configuration -> list of per-run booleans."""
    table: dict[str, dict[str, list[bool]]] = {}
    for config, runs in configs.items():
        for _number, run_dir in runs:
            grading = _load_json(run_dir / "grading.json") or {}
            for exp in grading.get("expectations", []):
                text = exp.get("text")
                if not text:
                    continue
                table.setdefault(text, {}).setdefault(config, []).append(bool(exp.get("passed")))
    return table


def _rates(per_config: dict[str, list[bool]]) -> list[float]:
    out = []
    for values in per_config.values():
        if values:
            out.append(sum(values) / len(values))
    return out


def _is_discriminating(
    per_config: dict[str, list[bool]],
    min_gap: float = DEFAULT_DISCRIMINATING_GAP,
) -> bool:
    """True when an assertion separates the configurations by at least ``min_gap``."""
    rates = _rates(per_config)
    if len(rates) < 2:
        return False
    return (max(rates) - min(rates)) >= min_gap


def build_report(
    iteration_dir: Path,
    min_density: int,
    min_ratio: float,
    min_runs: int,
    min_gap: float = DEFAULT_DISCRIMINATING_GAP,
) -> dict:
    findings: list[dict] = []
    cases: list[dict] = []

    eval_dirs = sorted(p for p in iteration_dir.glob("eval-*") if p.is_dir())
    if not eval_dirs:
        findings.append(
            {
                "severity": "high",
                "code": "no_eval_cases",
                "message": "No eval-* case directories found under iteration directory.",
                "where": str(iteration_dir),
            }
        )

    total_assertions = 0
    total_discriminating = 0

    for eval_dir in eval_dirs:
        meta = _load_json(eval_dir / "eval_metadata.json")
        if meta is None:
            findings.append(
                {
                    "severity": "medium",
                    "code": "metadata_missing",
                    "message": "Missing or unreadable eval_metadata.json; assertion kinds and judging modes cannot be verified.",
                    "where": str(eval_dir / "eval_metadata.json"),
                }
            )

        configs = _discover_configs(eval_dir)
        if not configs:
            findings.append(
                {
                    "severity": "high",
                    "code": "no_runs",
                    "message": "No configuration directories with grading.json found for this case.",
                    "where": str(eval_dir),
                }
            )
            continue
        if len(configs) < 2:
            findings.append(
                {
                    "severity": "high",
                    "code": "single_config_only",
                    "message": f"Only one configuration found ({', '.join(configs)}); a baseline is required to compute a delta.",
                    "where": str(eval_dir),
                }
            )

        specs = _assertion_specs(meta, configs)
        table = _pass_table(configs)

        if (meta or {}).get("evaluation_mode") == "subjective":
            rubric_name = (meta or {}).get("rubric") or "rubric.json"
            rubric_path = eval_dir / rubric_name
            if not rubric_path.exists():
                findings.append(
                    {
                        "severity": "medium",
                        "code": "subjective_without_rubric",
                        "message": f"Subjective case is missing rubric file {rubric_name}; blind voting requires a pre-registered rubric.",
                        "where": str(eval_dir),
                    }
                )
            cases.append(
                {
                    "eval_id": eval_dir.name,
                    "eval_name": (meta or {}).get("eval_name", ""),
                    "evaluation_mode": "subjective",
                    "rubric": rubric_name if rubric_path.exists() else None,
                    "assertion_count": 0,
                    "kinds": {},
                    "unclassified_assertions": 0,
                    "discriminating_assertions": 0,
                    "runs_per_config": {name: len(runs) for name, runs in configs.items()},
                    "timing_missing": [],
                    "ungraded_assertions": [],
                }
            )
            continue

        graded_texts = set(table)
        ungraded = [s["text"] for s in specs if s["text"] and s["text"] not in graded_texts]
        if ungraded:
            findings.append(
                {
                    "severity": "medium",
                    "code": "assertion_not_graded",
                    "message": f"{len(ungraded)} declared assertion(s) have no grading record in any grading.json.",
                    "where": str(eval_dir),
                }
            )

        kinds: dict[str, int] = {}
        unclassified = 0
        for spec in specs:
            kind = spec.get("kind")
            if kind in VALID_KINDS:
                kinds[kind] = kinds.get(kind, 0) + 1
            else:
                unclassified += 1

        if specs and unclassified:
            findings.append(
                {
                    "severity": "low",
                    "code": "assertion_kind_undeclared",
                    "message": f"{unclassified} assertion(s) omit kind (artifact/content/capability); capability coverage cannot be verified.",
                    "where": str(eval_dir),
                }
            )

        assertion_count = len(table) or len(specs)
        capability_count = kinds.get("capability", 0)
        discriminating = [
            text for text, per in table.items() if _is_discriminating(per, min_gap=min_gap)
        ]

        runs_per_config = {name: len(runs) for name, runs in configs.items()}
        timing_missing = [
            str(run_dir)
            for runs in configs.values()
            for _number, run_dir in runs
            if not (run_dir / "timing.json").exists()
        ]

        if assertion_count < min_density:
            findings.append(
                {
                    "severity": "medium",
                    "code": "assertion_density_low",
                    "message": (
                        f"Assertion density is {assertion_count}, below minimum {min_density}; "
                        f"a single flipped assertion shifts the case pass rate by ~{round(100 / max(assertion_count, 1))} percentage points."
                    ),
                    "where": str(eval_dir),
                }
            )

        if assertion_count and not capability_count:
            findings.append(
                {
                    "severity": "medium",
                    "code": "no_capability_assertion",
                    "message": "Case has no capability-class assertion: it tests the task rather than whether the Skill was actually applied.",
                    "where": str(eval_dir),
                }
            )

        if table and not discriminating:
            findings.append(
                {
                    "severity": "medium",
                    "code": "case_has_no_discriminating_assertion",
                    "message": f"Case has no discriminating assertions (gap >= {min_gap}); it provides no value-add evidence.",
                    "where": str(eval_dir),
                }
            )

        if timing_missing:
            findings.append(
                {
                    "severity": "medium",
                    "code": "timing_missing",
                    "message": f"{len(timing_missing)} run(s) are missing timing.json; Time collapses to 0 and Tokens falls back to output length.",
                    "where": str(eval_dir),
                }
            )

        below = {name: n for name, n in runs_per_config.items() if n < min_runs}
        if below:
            findings.append(
                {
                    "severity": "low",
                    "code": "runs_below_target",
                    "message": (
                        f"Run count below target {min_runs}: "
                        + ", ".join(f"{name}={n}" for name, n in below.items())
                        + "; variance cannot be estimated reliably."
                    ),
                    "where": str(eval_dir),
                }
            )

        total_assertions += assertion_count
        total_discriminating += len(discriminating)

        cases.append(
            {
                "eval_id": eval_dir.name,
                "eval_name": (meta or {}).get("eval_name", ""),
                "evaluation_mode": "objective",
                "assertion_count": assertion_count,
                "kinds": kinds,
                "unclassified_assertions": unclassified,
                "discriminating_assertions": len(discriminating),
                "runs_per_config": runs_per_config,
                "timing_missing": timing_missing,
                "ungraded_assertions": ungraded,
            }
        )

    discriminating_ratio = (
        round(total_discriminating / total_assertions, 4) if total_assertions else 0.0
    )

    if total_assertions and discriminating_ratio < min_ratio:
        findings.append(
            {
                "severity": "high",
                "code": "discriminating_ratio_low",
                "message": (
                    f"Discriminating assertion ratio {discriminating_ratio:.2f} is below minimum {min_ratio:.2f}; "
                    "treat aggregate pass-rate deltas as directional hints only, not proof of value-add."
                ),
                "where": str(iteration_dir),
            }
        )

    summary = {"high": 0, "medium": 0, "low": 0}
    for finding in findings:
        summary[finding["severity"]] = summary.get(finding["severity"], 0) + 1

    return {
        "ok": summary["high"] == 0 and summary["medium"] == 0,
        "iteration_dir": str(iteration_dir),
        "thresholds": {
            "min_density": min_density,
            "min_discriminating_ratio": min_ratio,
            "min_runs": min_runs,
            "discriminating_gap": min_gap,
        },
        "totals": {
            "cases": len(cases),
            "assertions": total_assertions,
            "discriminating_assertions": total_discriminating,
            "discriminating_ratio": discriminating_ratio,
        },
        "cases": cases,
        "findings": findings,
        "summary": summary,
    }


def render_text(report: dict) -> str:
    lines = [
        f"Eval design check: {report['iteration_dir']}",
        f"cases={report['totals']['cases']} assertions={report['totals']['assertions']} "
        f"discriminating={report['totals']['discriminating_assertions']} "
        f"ratio={report['totals']['discriminating_ratio']:.2f}",
        "",
    ]
    if not report["findings"]:
        lines.append("No findings.")
    for finding in report["findings"]:
        lines.append(f"[{finding['severity'].upper()}] {finding['code']}: {finding['message']}")
        lines.append(f"    at {finding['where']}")
    lines.append("")
    lines.append(
        f"summary: high={report['summary']['high']} "
        f"medium={report['summary']['medium']} low={report['summary']['low']}"
    )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Check whether a behavior-eval iteration design can support an effectiveness conclusion"
    )
    parser.add_argument("iteration_dir", type=Path, help="Path to the iteration directory")
    parser.add_argument("--json", action="store_true", help="Emit JSON instead of a text summary")
    parser.add_argument("--output", "-o", type=Path, help="Also write the JSON report to this path")
    parser.add_argument("--min-density", type=int, default=DEFAULT_MIN_DENSITY)
    parser.add_argument("--min-discriminating-ratio", type=float, default=DEFAULT_MIN_DISCRIMINATING_RATIO)
    parser.add_argument("--min-runs", type=int, default=DEFAULT_MIN_RUNS)
    parser.add_argument(
        "--discriminating-gap",
        type=float,
        default=DEFAULT_DISCRIMINATING_GAP,
        help="Minimum pass-rate gap between configurations for an assertion to count as discriminating",
    )
    args = parser.parse_args(argv)

    if not args.iteration_dir.exists():
        print(f"Directory not found: {args.iteration_dir}", file=sys.stderr)
        return 2

    report = build_report(
        args.iteration_dir,
        args.min_density,
        args.min_discriminating_ratio,
        args.min_runs,
        args.discriminating_gap,
    )

    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with open(args.output, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(report, handle, ensure_ascii=False, indent=2)
            handle.write("\n")

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(render_text(report))

    if report["summary"]["high"]:
        return 2
    if report["summary"]["medium"]:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
