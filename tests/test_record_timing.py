"""Standard-library tests for scripts/record_timing.py."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "skills" / "skill-engineer" / "scripts" / "record_timing.py"


class TestRecordTiming(unittest.TestCase):
    def test_rejects_non_positive_and_writes_unavailable_tokens(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            rd = Path(td) / "run-1"
            bad = subprocess.run([sys.executable, "-B", str(SCRIPT), str(rd), "--duration-ms", "0"], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(bad.returncode, 2)

            ok = subprocess.run([sys.executable, "-B", str(SCRIPT), str(rd), "--duration-ms", "1500"], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(ok.returncode, 0, ok.stderr)
            data = json.loads((rd / "timing.json").read_text(encoding="utf-8"))
            self.assertEqual(data["total_duration_seconds"], 1.5)
            self.assertIsNone(data["total_tokens"])
            self.assertEqual(data["tokens_source"], "unavailable")

            no_clobber = subprocess.run([sys.executable, "-B", str(SCRIPT), str(rd), "--duration-ms", "2000"], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(no_clobber.returncode, 1)

            forced = subprocess.run([sys.executable, "-B", str(SCRIPT), str(rd), "--duration-ms", "2000", "--total-tokens", "123", "--force"], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(forced.returncode, 0, forced.stderr)
            data2 = json.loads((rd / "timing.json").read_text(encoding="utf-8"))
            self.assertEqual(data2["total_tokens"], 123)
            self.assertEqual(data2["tokens_source"], "provider")


if __name__ == "__main__":
    unittest.main()
