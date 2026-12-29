"""Standard-library tests for scripts/render_trigger_review.py."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SKILL_DIR = REPO_ROOT / "skills" / "skill-engineer"
SCRIPT = SKILL_DIR / "scripts" / "render_trigger_review.py"


class TestRenderTriggerReview(unittest.TestCase):
    def test_renders_array_and_escapes_html_and_script_tags_offline(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            queries = root / "queries.json"
            queries.write_text(
                json.dumps(
                    [
                        {"query": "整理一下下载文件 </script><script>alert(1)</script>", "should_trigger": True},
                        {"query": "下载一个 PDF 阅读器", "should_trigger": False},
                    ],
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            out_html = root / "review.html"
            proc = subprocess.run(
                [
                    sys.executable, "-B", str(SCRIPT), str(queries),
                    "--output", str(out_html),
                    "--skill-name", "<b>demo</b>",
                    "--description", 'Desc "<script>x</script>"',
                ],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            summary = json.loads(proc.stdout)
            self.assertEqual(summary["query_count"], 2)
            self.assertEqual(summary["should_trigger_count"], 1)
            self.assertEqual(summary["should_not_trigger_count"], 1)

            html_text = out_html.read_text(encoding="utf-8")
            self.assertIn("&lt;b&gt;demo&lt;/b&gt;", html_text)
            self.assertIn("&lt;script&gt;x&lt;/script&gt;", html_text)
            self.assertIn("<\\/script>", html_text)
            self.assertNotIn("alert(1)</script>", html_text)
            self.assertNotIn("https://", html_text)
            self.assertNotIn("__EVAL_DATA_PLACEHOLDER__", html_text)

    def test_accepts_object_wrapper_and_loads_skill_dir_frontmatter(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            queries = root / "q.json"
            queries.write_text(
                json.dumps({"queries": [{"query": "做个技能", "should_trigger": True}]}, ensure_ascii=False),
                encoding="utf-8",
            )
            out_html = root / "out.html"
            proc = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), str(queries), "--output", str(out_html), "--skill-dir", str(SKILL_DIR)],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            summary = json.loads(proc.stdout)
            self.assertEqual(summary["skill_name"], "skill-engineer")
            self.assertIn("做个技能", out_html.read_text(encoding="utf-8"))

    def test_rejects_malformed_queries(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            bad = root / "bad.json"
            bad.write_text(json.dumps([{"query": "missing bool"}]), encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), str(bad), "--output", str(root / "o.html")],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(proc.returncode, 2)
            self.assertIn("should_trigger", proc.stderr)


if __name__ == "__main__":
    unittest.main()
