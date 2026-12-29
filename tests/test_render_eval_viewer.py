"""Standard-library tests for scripts/render_eval_viewer.py."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "skills" / "skill-engineer" / "scripts" / "render_eval_viewer.py"


class TestRenderEvalViewer(unittest.TestCase):
    def test_escapes_script_tag_and_preserves_utf8_offline(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td) / "iteration-1"
            out_dir = ws / "eval-0-xss" / "with_skill" / "outputs"
            out_dir.mkdir(parents=True)
            (ws / "eval-0-xss" / "eval_metadata.json").write_text(
                json.dumps({"eval_id": 0, "prompt": "检查中文输出与 </script> 转义"}, ensure_ascii=False),
                encoding="utf-8",
            )
            (out_dir / "report.txt").write_text("中文报告 </script><script>alert(1)</script>", encoding="utf-8")
            html_out = ws / "review.html"
            p = subprocess.run([sys.executable, "-B", str(SCRIPT), str(ws), "--output", str(html_out), "--skill-name", "demo"], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(p.returncode, 0, p.stderr)
            html = html_out.read_text(encoding="utf-8")
            self.assertIn("检查中文输出", html)
            self.assertIn("<\\/script>", html)
            self.assertNotIn("alert(1)</script>", html)
            self.assertNotIn("https://", html)


if __name__ == "__main__":
    unittest.main()
