"""Standard-library tests for skills/skill-engineer/scripts/skill_ops.py."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SKILL_DIR = REPO_ROOT / "skills" / "skill-engineer"
OPS = SKILL_DIR / "scripts" / "skill_ops.py"


def run_ops(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-B", str(OPS), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


class TestSkillOps(unittest.TestCase):
    def test_self_validate_and_checksums(self) -> None:
        v = run_ops("validate", str(SKILL_DIR))
        self.assertEqual(v.returncode, 0, v.stdout + v.stderr)
        c = run_ops("checksums", str(SKILL_DIR))
        self.assertEqual(c.returncode, 0, c.stdout + c.stderr)
        self.assertEqual(json.loads(c.stdout)["problems"], [])

    def test_self_preflight_has_only_expected_file_delete_highs(self) -> None:
        p = run_ops("preflight", str(SKILL_DIR))
        data = json.loads(p.stdout)
        self.assertEqual(data["coverage"], "full")
        highs = [c for c in data["capabilities"] if c["severity"] == "high"]
        self.assertTrue(all(h["category"] == "file_delete" and h["path"] == "scripts/skill_ops.py" for h in highs), highs)
        subprocs = [c for c in data["capabilities"] if "subprocess" in c["category"]]
        self.assertEqual(subprocs, [])
        remotes = [c for c in data["capabilities"] if "remote_" in c["category"]]
        self.assertEqual(remotes, [])

    def test_render_generic_and_platform_validation(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            body = root / "body.md"
            body.write_text("# Demo Skill\n\nStep-by-step instructions with Chinese 中文 note.\n", encoding="utf-8")
            out = root / "out"
            r = run_ops(
                "render", "sample-skill",
                "--description", "Validate a sample skill with clean UTF-8 output and instructions.",
                "--body-file", str(body),
                "--output-dir", str(out),
                "--requirements-confirmed", "--write-confirmed",
            )
            self.assertEqual(r.returncode, 0, r.stderr)
            skill_path = out / "sample-skill"
            self.assertEqual(run_ops("validate", str(skill_path)).returncode, 0)
            self.assertEqual(run_ops("validate", "--platform", "claude", str(skill_path)).returncode, 0)
            # WorkBuddy requires agent_created: true
            wb = run_ops("validate", "--platform", "workbuddy", str(skill_path))
            self.assertEqual(wb.returncode, 1)
            self.assertIn("agent_created", wb.stdout)
            # Packaged backward-compat alias treats agent_created as optional
            self.assertEqual(run_ops("validate", "--platform", "workbuddy", "--packaged", str(skill_path)).returncode, 0)

    def test_multiline_yaml_and_metadata_frontmatter(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            sk = Path(td) / "yaml-skill"
            sk.mkdir()
            (sk / "SKILL.md").write_text(
                "---\n"
                "name: yaml-skill\n"
                "description: >-\n"
                "  A reusable AgentSkills sample that demonstrates folded multiline\n"
                "  descriptions and one-level metadata maps.\n"
                "metadata:\n"
                "  author: JohnXJohn\n"
                "  tier: lite\n"
                "---\n\n"
                "# YAML Skill\n\nClean instructions.\n",
                encoding="utf-8",
            )
            v = run_ops("validate", str(sk))
            self.assertEqual(v.returncode, 0, v.stdout)
            # WorkBuddy requires version when omitted
            wb = run_ops("validate", "--platform", "workbuddy", str(sk))
            self.assertEqual(wb.returncode, 1)
            codes = {i["code"] for i in json.loads(wb.stdout)["issues"]}
            self.assertIn("version", codes)
            self.assertIn("agent_created", codes)

    def test_ast_replace_disambiguation(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            sk = Path(td) / "ast-skill"
            (sk / "scripts").mkdir(parents=True)
            (sk / "SKILL.md").write_text(
                "---\nname: ast-skill\ndescription: Test AST replace detection accuracy and false-positive elimination.\n---\n\n# Body\n",
                encoding="utf-8",
            )
            (sk / "scripts" / "safe.py").write_text(
                'target = "a/b"\n'
                'x = target.replace("/", "-")\n'
                'y = str(123).replace("1", "2", 1)\n',
                encoding="utf-8",
            )
            p_safe = run_ops("preflight", str(sk))
            self.assertEqual(p_safe.returncode, 0, p_safe.stdout)
            muts_safe = [c for c in json.loads(p_safe.stdout)["capabilities"] if c["category"] == "file_mutation"]
            self.assertEqual(muts_safe, [])

            (sk / "scripts" / "unsafe.py").write_text(
                'import os as _os\n'
                'from os import replace as r\n'
                'from pathlib import Path\n'
                '_os.replace("a", "b")\n'
                'r("a", "b")\n'
                'Path("a").replace("b")\n',
                encoding="utf-8",
            )
            p_unsafe = run_ops("preflight", str(sk))
            muts_unsafe = [c for c in json.loads(p_unsafe.stdout)["capabilities"] if c["category"] == "file_mutation"]
            self.assertEqual(len(muts_unsafe), 3, muts_unsafe)

    def test_checksums_detects_tampering(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            copy_dir = Path(td) / "skill-engineer"
            shutil.copytree(SKILL_DIR / "assets" / "dependency-kit", copy_dir / "assets" / "dependency-kit")
            shutil.copy2(SKILL_DIR / "checksums.txt", copy_dir / "checksums.txt")
            self.assertEqual(run_ops("checksums", str(copy_dir)).returncode, 0)
            (copy_dir / "assets" / "dependency-kit" / "check_environment.py").write_text("# modified\n", encoding="utf-8")
            bad = run_ops("checksums", str(copy_dir))
            self.assertEqual(bad.returncode, 1)
            self.assertEqual(json.loads(bad.stdout)["problems"][0]["issue"], "mismatch")

    def test_install_generic_requires_root_and_unversioned_overwrite(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            sk = root / "my-tool"
            sk.mkdir()
            (sk / "SKILL.md").write_text(
                "---\nname: my-tool\ndescription: Reusable tool without explicit version to test install safety gates.\n---\n\n# Tool\n",
                encoding="utf-8",
            )
            # generic without --install-root fails clearly
            no_root = run_ops("install", str(sk))
            self.assertEqual(no_root.returncode, 2)
            self.assertIn("--install-root", no_root.stderr)

            install_root = root / "dest-skills"
            state_dir = root / "state"
            dry = run_ops("install", str(sk), "--install-root", str(install_root), "--state-dir", str(state_dir))
            self.assertEqual(dry.returncode, 0, dry.stderr)
            self.assertTrue(json.loads(dry.stdout)["dry_run"])
            self.assertFalse((install_root / "my-tool").exists())

            first = run_ops(
                "install", str(sk), "--install-root", str(install_root), "--state-dir", str(state_dir),
                "--apply", "--install-confirmed",
            )
            self.assertEqual(first.returncode, 0, first.stderr)
            self.assertTrue((install_root / "my-tool" / "SKILL.md").exists())

            # Unversioned overwrite refused without explicit flag
            refused = run_ops(
                "install", str(sk), "--install-root", str(install_root), "--state-dir", str(state_dir),
                "--apply", "--install-confirmed",
            )
            self.assertEqual(refused.returncode, 1)
            self.assertIn("--allow-unversioned-overwrite", refused.stderr)

            allowed = run_ops(
                "install", str(sk), "--install-root", str(install_root), "--state-dir", str(state_dir),
                "--allow-unversioned-overwrite", "--apply", "--install-confirmed",
            )
            self.assertEqual(allowed.returncode, 0, allowed.stderr)
            self.assertIsNotNone(json.loads(allowed.stdout)["backup"])

    def test_package_and_backup(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            sk = root / "pkg-skill"
            sk.mkdir()
            (sk / "SKILL.md").write_text(
                "---\nname: pkg-skill\ndescription: Minimal skill used to test backup and package archive creation.\nversion: 1.0.0\n---\n\n# Pkg\n",
                encoding="utf-8",
            )
            pkg = run_ops("package", str(sk), "--output", str(root / "pkg.zip"), "--write-confirmed")
            self.assertEqual(pkg.returncode, 0, pkg.stderr)
            self.assertTrue((root / "pkg.zip").is_file())
            bak = run_ops("backup", str(sk), "--output", str(root / "bak.zip"), "--write-confirmed")
            self.assertEqual(bak.returncode, 0, bak.stderr)
            self.assertTrue((root / "bak.zip").is_file())
            # Backup refuses overwrite
            bak2 = run_ops("backup", str(sk), "--output", str(root / "bak.zip"), "--write-confirmed")
            self.assertEqual(bak2.returncode, 2)

    def test_doctor_pass_review_required_risk_ack_and_fail(self) -> None:
        # skill-engineer itself requires --risk-ack because of staging/lock file_delete calls
        no_ack = run_ops("doctor", str(SKILL_DIR))
        self.assertEqual(no_ack.returncode, 1, no_ack.stdout)
        self.assertEqual(json.loads(no_ack.stdout)["overall"], "review_required")

        with_ack = run_ops("doctor", str(SKILL_DIR), "--risk-ack", "Reviewed 7 file_delete lines")
        self.assertEqual(with_ack.returncode, 0, with_ack.stdout)
        self.assertEqual(json.loads(with_ack.stdout)["overall"], "pass_with_risk_ack")

        with_text = run_ops("doctor", str(SKILL_DIR), "--risk-ack", "Reviewed", "--text")
        self.assertEqual(with_text.returncode, 0, with_text.stdout)
        self.assertIn("Overall: PASS_WITH_RISK_ACK", with_text.stdout)

        # Clean skill without high preflight hits -> overall pass (exit 0)
        with tempfile.TemporaryDirectory() as td:
            sk = Path(td) / "clean-doc"
            sk.mkdir()
            (sk / "SKILL.md").write_text(
                "---\nname: clean-doc\ndescription: Clean instruction-only skill for testing unified doctor command.\n---\n\n# Clean\n",
                encoding="utf-8",
            )
            ok = run_ops("doctor", str(sk))
            self.assertEqual(ok.returncode, 0, ok.stdout)
            self.assertEqual(json.loads(ok.stdout)["overall"], "pass")

            # Tampered dependency-kit -> fail (exit 1)
            shutil.copytree(SKILL_DIR / "assets" / "dependency-kit", sk / "assets" / "dependency-kit")
            (sk / "assets" / "dependency-kit" / "check_environment.py").write_text("# tampered\n", encoding="utf-8")
            bad = run_ops("doctor", str(sk))
            self.assertEqual(bad.returncode, 1, bad.stdout)
            self.assertEqual(json.loads(bad.stdout)["overall"], "fail")

    def test_init_lite_standard_full_and_refuses_overwrite(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "generated"
            for tier, slug in (("lite", "demo-lite"), ("standard", "demo-std"), ("full", "demo-full")):
                r = run_ops("init", slug, "--tier", tier, "--out", str(out))
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                sk = out / slug
                doc = run_ops("doctor", str(sk))
                self.assertEqual(doc.returncode, 0, doc.stdout + doc.stderr)
                payload = json.loads(doc.stdout)
                self.assertEqual(payload["overall"], "pass", payload)
                self.assertEqual(payload["validate"]["issues"], [])
                self.assertEqual(payload["validate"]["warnings"], [])
                if tier == "standard":
                    self.assertTrue((sk / "scripts" / "run.py").is_file())
                    self.assertTrue((sk / "references" / "checklist.md").is_file())
                elif tier == "full":
                    self.assertTrue((sk / "skill-dependencies.json").is_file())
                    self.assertTrue((sk / "scripts" / "check_environment.py").is_file())
                    self.assertTrue((sk / "references" / "setup-guide.md").is_file())
            dup = run_ops("init", "demo-lite", "--tier", "lite", "--out", str(out))
            self.assertEqual(dup.returncode, 2)

    def test_description_budget_warning_and_paths_list(self) -> None:
        # skill-engineer itself should pass validate with 0 warnings
        self_val = json.loads(run_ops("validate", str(SKILL_DIR)).stdout)
        self.assertTrue(self_val["ok"])
        self.assertEqual(self_val["warnings"], [])

        with tempfile.TemporaryDirectory() as td:
            sk = Path(td) / "budget-skill"
            sk.mkdir()
            long_desc = "Reusable workflow helper. " * 16  # > 350 chars, < 1024 chars
            (sk / "SKILL.md").write_text(
                "---\n"
                "name: budget-skill\n"
                f"description: {json.dumps(long_desc.strip())}\n"
                'when_to_use: "check budget, test paths"\n'
                "paths:\n"
                '  - "src/**/*.py"\n'
                '  - "tests/**/*.py"\n'
                "---\n\n"
                "# Budget Skill\n\nClean instructions.\n",
                encoding="utf-8",
            )
            res = run_ops("validate", str(sk))
            self.assertEqual(res.returncode, 0, res.stdout)
            data = json.loads(res.stdout)
            self.assertTrue(data["ok"])
            self.assertEqual(data["issues"], [])
            self.assertEqual(len(data["warnings"]), 1)
            self.assertEqual(data["warnings"][0]["code"], "description_budget")

            # Verify 1-level YAML list parsing directly
            sys.path.insert(0, str(SKILL_DIR / "scripts"))
            from _ops_validate import parse_frontmatter
            meta, _, fm_issues = parse_frontmatter((sk / "SKILL.md").read_text(encoding="utf-8"))
            self.assertEqual(fm_issues, [])
            self.assertEqual(meta["paths"], ["src/**/*.py", "tests/**/*.py"])

    def test_lite_example_pr_risk_brief_passes_doctor(self) -> None:
        lite_dir = REPO_ROOT / "examples" / "pr-risk-brief" / "pr-risk-brief"
        res = run_ops("doctor", str(lite_dir))
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        data = json.loads(res.stdout)
        self.assertEqual(data["overall"], "pass")
        self.assertEqual(data["validate"]["warnings"], [])


if __name__ == "__main__":
    unittest.main()
