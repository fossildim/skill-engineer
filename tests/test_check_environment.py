"""Standard-library tests for assets/dependency-kit/check_environment.py."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

CHECKER = Path(__file__).resolve().parents[1] / "skills" / "skill-engineer" / "assets" / "dependency-kit" / "check_environment.py"


def make_manifest(mcp_required: bool = False) -> dict:
    return {
        "schema_version": "1",
        "capabilities": ["core", "remote"],
        "functional_degradations": [
            {
                "capability": "core",
                "trigger": "local runtime missing",
                "fallback": "manual steps",
                "user_input": "",
                "limitations": "no automation",
                "evidence_label": "verified",
                "recovery": "install Python",
                "stop_condition": "none",
            },
            {
                "capability": "remote",
                "trigger": "MCP unavailable",
                "fallback": "offline mode",
                "user_input": "export JSON",
                "limitations": "not live",
                "evidence_label": "partial",
                "recovery": "register MCP",
                "stop_condition": "none",
            },
        ],
        "dependencies": [
            {
                "id": "demo-mcp",
                "type": "mcp",
                "required": mcp_required,
                "auth_type": "none",
                "capabilities": ["remote"],
                "checks": [
                    {"id": "reg", "type": "mcp", "required": True, "server": "demo"},
                    {"id": "live", "type": "mcp_probe", "required": True, "target": "demo.ping"},
                ],
                "setup": {
                    "official_home_url": "https://example.com",
                    "official_docs_url": "https://example.com/docs",
                    "steps": ["Register MCP server"],
                    "verify": "Run ping",
                    "security": "Least privilege",
                    "verified_at": "2026-12-29",
                    "applies_to_version": "1.0.0",
                },
                "degradation": [
                    {
                        "capability": "remote",
                        "trigger": "MCP missing",
                        "fallback": "offline mode",
                        "user_input": "export JSON",
                        "limitations": "not live",
                        "evidence_label": "partial",
                        "recovery": "register MCP",
                        "stop_condition": "none",
                    }
                ],
            }
        ],
    }


class TestCheckEnvironment(unittest.TestCase):
    def test_ready_and_partial_and_needs_setup_with_explicit_mcp_config(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            manifest = root / "skill-dependencies.json"
            manifest.write_text(json.dumps(make_manifest(mcp_required=False)), encoding="utf-8")
            mcp_cfg = root / "mcp.json"
            mcp_cfg.write_text(json.dumps({"mcpServers": {"demo": {}}}), encoding="utf-8")
            probes = root / "probes.json"
            probes.write_text(
                json.dumps({
                    "demo-mcp": {
                        "live": {
                            "check_type": "mcp_probe",
                            "target": "demo.ping",
                            "status": "ready",
                            "reason_code": "ok",
                            "checked_at": "2026-12-29T00:00:00Z",
                        }
                    }
                }),
                encoding="utf-8",
            )
            p_ready = subprocess.run(
                [sys.executable, "-B", str(CHECKER), "--manifest", str(manifest), "--mcp-config", str(mcp_cfg), "--probe-results", str(probes)],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(p_ready.returncode, 0, p_ready.stdout)
            self.assertEqual(json.loads(p_ready.stdout)["status"], "ready")

            # Missing optional MCP -> partial (exit 0)
            p_part = subprocess.run(
                [sys.executable, "-B", str(CHECKER), "--manifest", str(manifest), "--mcp-config", str(root / "missing.json")],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(p_part.returncode, 0)
            self.assertEqual(json.loads(p_part.stdout)["status"], "partial")

            # Missing required MCP -> needs_setup (exit 1)
            manifest.write_text(json.dumps(make_manifest(mcp_required=True)), encoding="utf-8")
            p_req = subprocess.run(
                [sys.executable, "-B", str(CHECKER), "--manifest", str(manifest), "--mcp-config", str(root / "missing.json")],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(p_req.returncode, 1)
            self.assertEqual(json.loads(p_req.stdout)["status"], "needs_setup")

    def test_out_of_scope_file_check_is_masked(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            manifest = make_manifest(mcp_required=True)
            manifest["dependencies"][0] = {
                "id": "local-file",
                "type": "local-tool",
                "required": True,
                "auth_type": "none",
                "capabilities": ["core"],
                "checks": [{"id": "secret-probe", "type": "file", "required": True, "path": str(root / "super_secret_file.txt")}],
                "setup": {
                    "official_home_url": "https://example.com",
                    "official_docs_url": "https://example.com/docs",
                    "steps": ["Provide local file"],
                    "verify": "Check exists",
                    "security": "Scoped",
                    "verified_at": "2026-12-29",
                    "applies_to_version": "1.0.0",
                },
                "degradation": [
                    {
                        "capability": "core",
                        "trigger": "missing",
                        "fallback": "manual",
                        "user_input": "",
                        "limitations": "none",
                        "evidence_label": "verified",
                        "recovery": "grant root",
                        "stop_condition": "none",
                    }
                ],
            }
            mpath = root / "manifest.json"
            mpath.write_text(json.dumps(manifest), encoding="utf-8")
            p = subprocess.run([sys.executable, "-B", str(CHECKER), "--manifest", str(mpath)], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(p.returncode, 1)
            detail = json.loads(p.stdout)["dependencies"][0]["checks"][0]["detail"]
            self.assertIn(".../super_secret_file.txt", detail)
            self.assertNotIn(str(root), detail)


if __name__ == "__main__":
    unittest.main()
