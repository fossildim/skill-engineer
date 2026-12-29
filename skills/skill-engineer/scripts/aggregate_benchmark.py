#!/usr/bin/env python3
"""Aggregate individual behavior-eval run results into benchmark summary statistics.

Reads ``grading.json`` and sibling ``timing.json`` files from run directories
and produces ``benchmark.json`` and ``benchmark.md`` with mean, stddev, min, max,
and primary-minus-baseline deltas.

Usage:
    python aggregate_benchmark.py <benchmark_dir> [options]
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path

PRIMARY_CONFIG_PRIORITY = ("with_skill", "new_skill", "treatment", "candidate")
BASELINE_CONFIG_PRIORITY = ("without_skill", "old_skill", "baseline", "control")


def calculate_stats(values: list[float]) -> dict:
    """Calculate mean, sample stddev, min, and max for a list of numeric values."""
    if not values:
        return {"mean": 0.0, "stddev": 0.0, "min": 0.0, "max": 0.0}

    n = len(values)
    mean = sum(values) / n
    if n > 1:
        variance = sum((x - mean) ** 2 for x in values) / (n - 1)
        stddev = math.sqrt(variance)
    else:
        stddev = 0.0

    return {
        "mean": round(mean, 4),
        "stddev": round(stddev, 4),
        "min": round(min(values), 4),
        "max": round(max(values), 4),
    }


def choose_config_pair(
    configs: list[str],
    primary: str | None = None,
    baseline: str | None = None,
) -> tuple[str | None, str | None]:
    """Select (primary, baseline) deterministically without flipping delta on alphabetical order."""
    if not configs:
        return None, None
    if primary and primary not in configs:
        raise ValueError(f"--primary config '{primary}' not found in {configs}")
    if baseline and baseline not in configs:
        raise ValueError(f"--baseline config '{baseline}' not found in {configs}")
    if primary and baseline:
        return primary, baseline

    chosen_primary = primary
    chosen_baseline = baseline
    if chosen_primary is None:
        for candidate in PRIMARY_CONFIG_PRIORITY:
            if candidate in configs and candidate != chosen_baseline:
                chosen_primary = candidate
                break
    if chosen_baseline is None:
        for candidate in BASELINE_CONFIG_PRIORITY:
            if candidate in configs and candidate != chosen_primary:
                chosen_baseline = candidate
                break
    for name in configs:
        if chosen_primary is None and name != chosen_baseline:
            chosen_primary = name
        elif chosen_baseline is None and name != chosen_primary:
            chosen_baseline = name
    return chosen_primary, chosen_baseline


def load_run_results(benchmark_dir: Path) -> dict[str, list[dict]]:
    """Load all run results from a benchmark directory keyed by configuration name."""
    runs_dir = benchmark_dir / "runs"
    if runs_dir.exists():
        search_dir = runs_dir
    elif list(benchmark_dir.glob("eval-*")):
        search_dir = benchmark_dir
    else:
        print(f"No eval directories found in {benchmark_dir} or {benchmark_dir / 'runs'}")
        return {}

    results: dict[str, list[dict]] = {}

    for eval_idx, eval_dir in enumerate(sorted(search_dir.glob("eval-*"))):
        if not eval_dir.is_dir():
            continue
        eval_name = eval_dir.name
        metadata_path = eval_dir / "eval_metadata.json"
        if metadata_path.exists():
            try:
                with open(metadata_path, encoding="utf-8-sig") as mf:
                    meta = json.load(mf)
                eval_id = meta.get("eval_id", eval_idx)
                eval_name = meta.get("eval_name") or eval_dir.name
            except (OSError, UnicodeError, json.JSONDecodeError):
                eval_id = eval_idx
        else:
            try:
                eval_id = int(eval_dir.name.split("-")[1])
            except (IndexError, ValueError):
                eval_id = eval_idx

        for config_dir in sorted(eval_dir.iterdir()):
            if not config_dir.is_dir():
                continue

            run_dirs: list[tuple[int, Path]] = []
            for candidate in sorted(config_dir.glob("run-*")):
                try:
                    run_dirs.append((int(candidate.name.split("-")[1]), candidate))
                except (IndexError, ValueError):
                    continue
            if not run_dirs:
                if (config_dir / "grading.json").exists():
                    run_dirs = [(1, config_dir)]
                else:
                    continue

            config = config_dir.name
            results.setdefault(config, [])

            for run_number, run_dir in run_dirs:
                grading_file = run_dir / "grading.json"
                if not grading_file.exists():
                    print(f"Warning: grading.json not found in {run_dir}")
                    continue
                try:
                    with open(grading_file, encoding="utf-8-sig") as f:
                        grading = json.load(f)
                except (OSError, UnicodeError, json.JSONDecodeError) as exc:
                    print(f"Warning: Invalid JSON in {grading_file}: {exc}")
                    continue

                result: dict = {
                    "eval_id": eval_id,
                    "eval_name": eval_name,
                    "run_number": run_number,
                    "pass_rate": grading.get("summary", {}).get("pass_rate", 0.0),
                    "passed": grading.get("summary", {}).get("passed", 0),
                    "failed": grading.get("summary", {}).get("failed", 0),
                    "total": grading.get("summary", {}).get("total", 0),
                }

                # Timing & tokens: always inspect sibling timing.json so real total_tokens is never lost
                # when grading.json already contains total_duration_seconds.
                timing = grading.get("timing", {})
                result["time_seconds"] = timing.get("total_duration_seconds", 0.0)
                tokens_value = timing.get("total_tokens", None)
                tokens_source = timing.get("tokens_source", "provider" if tokens_value is not None else "unavailable")

                timing_file = run_dir / "timing.json"
                if timing_file.exists():
                    try:
                        with open(timing_file, encoding="utf-8-sig") as tf:
                            timing_data = json.load(tf)
                        if not result["time_seconds"] and timing_data.get("total_duration_seconds") is not None:
                            result["time_seconds"] = timing_data.get("total_duration_seconds", 0.0)
                        if tokens_value is None and "total_tokens" in timing_data:
                            tokens_value = timing_data.get("total_tokens")
                            tokens_source = timing_data.get(
                                "tokens_source",
                                "provider" if tokens_value is not None else "unavailable",
                            )
                    except (OSError, UnicodeError, json.JSONDecodeError):
                        pass

                metrics = grading.get("execution_metrics", {})
                result["tool_calls"] = metrics.get("total_tool_calls", 0)
                result["errors"] = metrics.get("errors_encountered", 0)

                # Preserve explicit 0; only fall back to output_chars proxy when tokens_value is None.
                if tokens_value is None:
                    proxy = metrics.get("output_chars")
                    if proxy is not None:
                        result["tokens"] = proxy
                        result["tokens_source"] = "output_chars_proxy"
                    else:
                        result["tokens"] = 0
                        result["tokens_source"] = "unavailable"
                else:
                    result["tokens"] = tokens_value
                    result["tokens_source"] = tokens_source or "provider"

                raw_expectations = grading.get("expectations", [])
                for exp in raw_expectations:
                    if "text" not in exp or "passed" not in exp:
                        print(f"Warning: expectation in {grading_file} missing required fields (text, passed, evidence): {exp}")
                result["expectations"] = raw_expectations

                notes_summary = grading.get("user_notes_summary", {})
                notes: list[str] = []
                notes.extend(notes_summary.get("uncertainties", []))
                notes.extend(notes_summary.get("needs_review", []))
                notes.extend(notes_summary.get("workarounds", []))
                result["notes"] = notes

                results[config].append(result)

    return results


def aggregate_results(
    results: dict[str, list[dict]],
    *,
    primary_config: str | None = None,
    baseline_config: str | None = None,
) -> dict:
    """Aggregate run results into summary statistics and primary-minus-baseline delta."""
    run_summary: dict = {}
    configs = list(results.keys())
    chosen_primary, chosen_baseline = choose_config_pair(configs, primary_config, baseline_config)

    ordered_configs: list[str] = []
    if chosen_primary:
        ordered_configs.append(chosen_primary)
    if chosen_baseline and chosen_baseline not in ordered_configs:
        ordered_configs.append(chosen_baseline)
    for name in configs:
        if name not in ordered_configs:
            ordered_configs.append(name)

    for config in ordered_configs:
        runs = results.get(config, [])
        if not runs:
            run_summary[config] = {
                "pass_rate": {"mean": 0.0, "stddev": 0.0, "min": 0.0, "max": 0.0},
                "time_seconds": {"mean": 0.0, "stddev": 0.0, "min": 0.0, "max": 0.0},
                "tokens": {"mean": 0, "stddev": 0, "min": 0, "max": 0},
                "tokens_sources": [],
            }
            continue

        pass_rates = [r["pass_rate"] for r in runs]
        times = [r["time_seconds"] for r in runs]
        tokens = [r["tokens"] for r in runs]
        token_sources = sorted({r.get("tokens_source", "unavailable") for r in runs})

        run_summary[config] = {
            "pass_rate": calculate_stats(pass_rates),
            "time_seconds": calculate_stats(times),
            "tokens": calculate_stats(tokens),
            "tokens_sources": token_sources,
        }

    primary_stats = run_summary.get(chosen_primary, {}) if chosen_primary else {}
    baseline_stats = run_summary.get(chosen_baseline, {}) if chosen_baseline else {}

    delta_pass_rate = primary_stats.get("pass_rate", {}).get("mean", 0) - baseline_stats.get("pass_rate", {}).get("mean", 0)
    delta_time = primary_stats.get("time_seconds", {}).get("mean", 0) - baseline_stats.get("time_seconds", {}).get("mean", 0)
    delta_tokens = primary_stats.get("tokens", {}).get("mean", 0) - baseline_stats.get("tokens", {}).get("mean", 0)

    run_summary["delta"] = {
        "pass_rate": f"{delta_pass_rate:+.2f}",
        "time_seconds": f"{delta_time:+.1f}",
        "tokens": f"{delta_tokens:+.0f}",
    }
    return run_summary


def generate_benchmark(
    benchmark_dir: Path,
    skill_name: str = "",
    skill_path: str = "",
    *,
    executor_model: str = "unspecified",
    analyzer_model: str = "unspecified",
    primary_config: str | None = None,
    baseline_config: str | None = None,
) -> dict:
    """Generate complete benchmark.json payload from run results."""
    results = load_run_results(benchmark_dir)
    chosen_primary, chosen_baseline = choose_config_pair(list(results.keys()), primary_config, baseline_config)
    run_summary = aggregate_results(results, primary_config=chosen_primary, baseline_config=chosen_baseline)

    runs = []
    ordered_configs = [k for k in run_summary if k != "delta"]
    for config in ordered_configs:
        for result in results.get(config, []):
            runs.append(
                {
                    "eval_id": result["eval_id"],
                    "eval_name": result["eval_name"],
                    "configuration": config,
                    "run_number": result["run_number"],
                    "result": {
                        "pass_rate": result["pass_rate"],
                        "passed": result["passed"],
                        "failed": result["failed"],
                        "total": result["total"],
                        "time_seconds": result["time_seconds"],
                        "tokens": result["tokens"],
                        "tokens_source": result["tokens_source"],
                        "tool_calls": result["tool_calls"],
                        "errors": result["errors"],
                    },
                    "expectations": result["expectations"],
                    "notes": result["notes"],
                }
            )

    eval_ids = sorted({r["eval_id"] for config_runs in results.values() for r in config_runs})
    runs_by_config: dict[str, int] = {}
    for config in ordered_configs:
        per_eval: dict[int, int] = {}
        for r in results.get(config, []):
            per_eval[r["eval_id"]] = per_eval.get(r["eval_id"], 0) + 1
        runs_by_config[config] = len(results.get(config, [])) if not per_eval else (
            next(iter(per_eval.values())) if len(set(per_eval.values())) == 1 else len(results.get(config, []))
        )

    counts = set()
    for config in ordered_configs:
        per_eval_counts: dict[int, int] = {}
        for r in results.get(config, []):
            per_eval_counts[r["eval_id"]] = per_eval_counts.get(r["eval_id"], 0) + 1
        counts.update(per_eval_counts.values())
    runs_per_configuration = next(iter(counts)) if len(counts) == 1 else None

    token_sources = sorted({r["result"]["tokens_source"] for r in runs})

    return {
        "metadata": {
            "skill_name": skill_name or "unspecified",
            "skill_path": skill_path or "unspecified",
            "executor_model": executor_model,
            "analyzer_model": analyzer_model,
            "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "evals_run": eval_ids,
            "primary_configuration": chosen_primary,
            "baseline_configuration": chosen_baseline,
            "runs_per_configuration": runs_per_configuration,
            "runs_by_configuration": runs_by_config,
            "tokens_sources": token_sources,
        },
        "runs": runs,
        "run_summary": run_summary,
        "notes": [],
    }


def generate_markdown(benchmark: dict) -> str:
    """Generate human-readable benchmark.md from benchmark data."""
    metadata = benchmark["metadata"]
    run_summary = benchmark["run_summary"]

    configs = [k for k in run_summary if k != "delta"]
    config_a = configs[0] if len(configs) >= 1 else "config_a"
    config_b = configs[1] if len(configs) >= 2 else "config_b"
    label_a = config_a.replace("_", " ").title()
    label_b = config_b.replace("_", " ").title()

    runs_label = (
        f"{metadata['runs_per_configuration']} runs each per configuration"
        if metadata.get("runs_per_configuration") is not None
        else f"imbalanced runs: {metadata.get('runs_by_configuration', {})}"
    )
    sources = ", ".join(metadata.get("tokens_sources") or ["unavailable"])

    lines = [
        f"# Skill Benchmark: {metadata['skill_name']}",
        "",
        f"**Model**: {metadata['executor_model']}",
        f"**Date**: {metadata['timestamp']}",
        f"**Evals**: {', '.join(map(str, metadata['evals_run']))} ({runs_label})",
        f"**Tokens Source**: {sources}",
        "",
        "## Summary",
        "",
        f"| Metric | {label_a} | {label_b} | Delta ({label_a} - {label_b}) |",
        "|--------|------------|---------------|-------------------------------|",
    ]

    a_summary = run_summary.get(config_a, {})
    b_summary = run_summary.get(config_b, {})
    delta = run_summary.get("delta", {})

    a_pr = a_summary.get("pass_rate", {})
    b_pr = b_summary.get("pass_rate", {})
    lines.append(
        f"| Pass Rate | {a_pr.get('mean', 0) * 100:.0f}% ± {a_pr.get('stddev', 0) * 100:.0f}% | "
        f"{b_pr.get('mean', 0) * 100:.0f}% ± {b_pr.get('stddev', 0) * 100:.0f}% | {delta.get('pass_rate', '—')} |"
    )

    a_time = a_summary.get("time_seconds", {})
    b_time = b_summary.get("time_seconds", {})
    lines.append(
        f"| Time | {a_time.get('mean', 0):.1f}s ± {a_time.get('stddev', 0):.1f}s | "
        f"{b_time.get('mean', 0):.1f}s ± {b_time.get('stddev', 0):.1f}s | {delta.get('time_seconds', '—')}s |"
    )

    a_tokens = a_summary.get("tokens", {})
    b_tokens = b_summary.get("tokens", {})
    lines.append(
        f"| Tokens | {a_tokens.get('mean', 0):.0f} ± {a_tokens.get('stddev', 0):.0f} | "
        f"{b_tokens.get('mean', 0):.0f} ± {b_tokens.get('stddev', 0):.0f} | {delta.get('tokens', '—')} |"
    )

    if benchmark.get("notes"):
        lines.extend(["", "## Notes", ""])
        for note in benchmark["notes"]:
            lines.append(f"- {note}")

    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Aggregate benchmark run results into summary statistics")
    parser.add_argument("benchmark_dir", type=Path, help="Path to the benchmark/iteration directory")
    parser.add_argument("--skill-name", default="", help="Name of the skill being benchmarked")
    parser.add_argument("--skill-path", default="", help="Path to the skill being benchmarked")
    parser.add_argument("--executor-model", default="unspecified", help="Executor model label")
    parser.add_argument("--analyzer-model", default="unspecified", help="Analyzer model label")
    parser.add_argument("--primary", default=None, help="Primary configuration directory name")
    parser.add_argument("--baseline", default=None, help="Baseline configuration directory name")
    parser.add_argument("--output", "-o", type=Path, help="Output path for benchmark.json")
    args = parser.parse_args(argv)

    if not args.benchmark_dir.exists():
        print(f"Directory not found: {args.benchmark_dir}", file=sys.stderr)
        return 1

    try:
        benchmark = generate_benchmark(
            args.benchmark_dir,
            args.skill_name,
            args.skill_path,
            executor_model=args.executor_model,
            analyzer_model=args.analyzer_model,
            primary_config=args.primary,
            baseline_config=args.baseline,
        )
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    output_json = args.output or (args.benchmark_dir / "benchmark.json")
    output_md = output_json.with_suffix(".md")
    output_json.parent.mkdir(parents=True, exist_ok=True)

    with open(output_json, "w", encoding="utf-8", newline="\n") as f:
        json.dump(benchmark, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print(f"Generated: {output_json}")

    markdown = generate_markdown(benchmark)
    with open(output_md, "w", encoding="utf-8", newline="\n") as f:
        f.write(markdown)
    print(f"Generated: {output_md}")

    run_summary = benchmark["run_summary"]
    configs = [k for k in run_summary if k != "delta"]
    delta = run_summary.get("delta", {})
    print("\nSummary:")
    for config in configs:
        pr = run_summary[config]["pass_rate"]["mean"]
        label = config.replace("_", " ").title()
        print(f"  {label}: {pr * 100:.1f}% pass rate")
    print(f"  Delta: {delta.get('pass_rate', '—')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
