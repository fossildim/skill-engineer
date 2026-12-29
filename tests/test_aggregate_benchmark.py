"""Standard-library tests for scripts/aggregate_benchmark.py."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "skills" / "skill-engineer" / "scripts" / "aggregate_benchmark.py"


def write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)


class TestAggregateBenchmark(unittest.TestCase):
    def test_preserves_timing_tokens_explicit_zero_and_delta_sign(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            it = Path(td) / "iteration-1"
            ev = it / "eval-0-chinese"
            write_json(ev / "eval_metadata.json", {"eval_id": 0, "eval_name": "中文用例", "prompt": "测试中文"})
            # baseline sorts BEFORE with_skill alphabetically — delta MUST still be with_skill - baseline!
            for cfg, rate, tok in (("baseline", 0.25, 0), ("with_skill", 1.0, 500)):
                for r in (1, 2):
                    rd = ev / cfg / f"run-{r}"
                    write_json(
                        rd / "grading.json",
                        {
                            "expectations": [{"text": "A", "passed": rate == 1.0, "evidence": "中文证据"}],
                            "summary": {"passed": 1 if rate == 1.0 else 0, "failed": 0 if rate == 1.0 else 1, "total": 1, "pass_rate": rate},
                            "timing": {"total_duration_seconds": 2.5},
                            "execution_metrics": {"output_chars": 9999},
                        },
                    )
                    write_json(rd / "timing.json", {"duration_ms": 2500, "total_duration_seconds": 2.5, "total_tokens": tok, "tokens_source": "provider"})
            p = subprocess.run([sys.executable, "-B", str(SCRIPT), str(it), "--skill-name", "demo", "--executor-model", "test-model"], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(p.returncode, 0, p.stderr)
            data = json.loads((it / "benchmark.json").read_text(encoding="utf-8"))
            self.assertEqual(data["metadata"]["primary_configuration"], "with_skill")
            self.assertEqual(data["metadata"]["baseline_configuration"], "baseline")
            self.assertEqual(data["metadata"]["runs_per_configuration"], 2)
            self.assertEqual(data["metadata"]["executor_model"], "test-model")
            self.assertEqual(data["run_summary"]["baseline"]["tokens"]["mean"], 0.0)
            self.assertEqual(data["run_summary"]["with_skill"]["tokens"]["mean"], 500.0)
            self.assertEqual(data["run_summary"]["delta"]["pass_rate"], "+0.75")
            self.assertEqual(data["runs"][0]["eval_name"], "中文用例")
            md = (it / "benchmark.md").read_text(encoding="utf-8")
            self.assertIn("2 runs each per configuration", md)

    def test_imbalanced_runs_sets_runs_per_configuration_null(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            it = Path(td) / "iteration-1"
            ev = it / "eval-0-unbal"
            for cfg, count in (("with_skill", 2), ("without_skill", 1)):
                for r in range(1, count + 1):
                    write_json(
                        ev / cfg / f"run-{r}" / "grading.json",
                        {"expectations": [], "summary": {"passed": 1, "failed": 0, "total": 1, "pass_rate": 1.0}, "execution_metrics": {"output_chars": 42}},
                    )
            p = subprocess.run([sys.executable, "-B", str(SCRIPT), str(it)], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(p.returncode, 0, p.stderr)
            data = json.loads((it / "benchmark.json").read_text(encoding="utf-8"))
            self.assertIsNone(data["metadata"]["runs_per_configuration"])
            self.assertEqual(data["metadata"]["runs_by_configuration"], {"with_skill": 2, "without_skill": 1})
            self.assertEqual(data["metadata"]["tokens_sources"], ["output_chars_proxy"])


if __name__ == "__main__":
    unittest.main()
