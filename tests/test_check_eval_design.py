"""Standard-library tests for scripts/check_eval_design.py."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "skills" / "skill-engineer" / "scripts" / "check_eval_design.py"


def write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)


class TestCheckEvalDesign(unittest.TestCase):
    def _build_gap_fixture(self, it: Path) -> None:
        ev = it / "eval-0-gap"
        exps = [{"text": f"A{i}", "kind": "capability" if i == 0 else "content", "judged_by": "script"} for i in range(6)]
        write_json(ev / "eval_metadata.json", {"eval_id": 0, "eval_name": "gap-case", "prompt": "test", "expectations": exps})
        for cfg in ("baseline", "with_skill"):
            for r in range(1, 4):
                rd = ev / cfg / f"run-{r}"
                if cfg == "baseline":
                    passes = [False, False, False, True, True, True]
                else:
                    passes = [True, True, True, True, True, True] if r <= 2 else [False, False, False, True, True, True]
                write_json(
                    rd / "grading.json",
                    {
                        "expectations": [{"text": f"A{i}", "passed": passes[i], "evidence": "e"} for i in range(6)],
                        "summary": {"passed": sum(passes), "failed": 6 - sum(passes), "total": 6, "pass_rate": round(sum(passes) / 6, 4)},
                    },
                )
                write_json(rd / "timing.json", {"duration_ms": 1000, "total_duration_seconds": 1.0, "total_tokens": None, "tokens_source": "unavailable"})

    def test_discriminating_gap_flag_is_honored(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            it = Path(td) / "iteration-1"
            self._build_gap_fixture(it)
            p05 = subprocess.run([sys.executable, "-B", str(SCRIPT), str(it), "--discriminating-gap", "0.5", "--json"], capture_output=True, text=True, encoding="utf-8")
            p08 = subprocess.run([sys.executable, "-B", str(SCRIPT), str(it), "--discriminating-gap", "0.8", "--json"], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(p05.returncode, 0, p05.stdout)
            self.assertEqual(json.loads(p05.stdout)["totals"]["discriminating_ratio"], 0.5)
            self.assertEqual(p08.returncode, 2, p08.stdout)
            self.assertEqual(json.loads(p08.stdout)["totals"]["discriminating_ratio"], 0.0)

    def test_missing_capability_and_timing_report_medium(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            it = Path(td) / "iteration-1"
            ev = it / "eval-0-weak"
            exps = [{"text": f"A{i}", "kind": "content", "judged_by": "script"} for i in range(4)]
            write_json(ev / "eval_metadata.json", {"eval_id": 0, "eval_name": "weak", "prompt": "t", "expectations": exps})
            for cfg, val in (("with_skill", True), ("without_skill", False)):
                write_json(
                    ev / cfg / "run-1" / "grading.json",
                    {"expectations": [{"text": f"A{i}", "passed": val, "evidence": "e"} for i in range(4)], "summary": {"passed": 4 if val else 0, "failed": 0 if val else 4, "total": 4, "pass_rate": 1.0 if val else 0.0}},
                )
            p = subprocess.run([sys.executable, "-B", str(SCRIPT), str(it), "--json"], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(p.returncode, 1)
            codes = {f["code"] for f in json.loads(p.stdout)["findings"]}
            self.assertIn("assertion_density_low", codes)
            self.assertIn("no_capability_assertion", codes)
            self.assertIn("timing_missing", codes)

    def test_subjective_mode_requires_rubric(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            it = Path(td) / "iteration-1"
            ev = it / "eval-0-subj"
            write_json(ev / "eval_metadata.json", {"eval_id": 0, "eval_name": "tone", "evaluation_mode": "subjective", "rubric": "rubric.json", "expectations": []})
            write_json(ev / "with_skill" / "run-1" / "grading.json", {"expectations": [], "summary": {"passed": 0, "failed": 0, "total": 0, "pass_rate": 0}})
            write_json(ev / "without_skill" / "run-1" / "grading.json", {"expectations": [], "summary": {"passed": 0, "failed": 0, "total": 0, "pass_rate": 0}})
            p = subprocess.run([sys.executable, "-B", str(SCRIPT), str(it), "--json"], capture_output=True, text=True, encoding="utf-8")
            codes = {f["code"] for f in json.loads(p.stdout)["findings"]}
            self.assertIn("subjective_without_rubric", codes)


if __name__ == "__main__":
    unittest.main()
