#!/usr/bin/env python3
"""Deterministic Skill creation, validation, preflight, packaging, backup, and installation."""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import unicodedata
import uuid
import zipfile
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
VERSION_RE = re.compile(
    r"^((?:0|[1-9][0-9]{0,5}))\.((?:0|[1-9][0-9]{0,5}))\.((?:0|[1-9][0-9]{0,5}))$",
    re.ASCII,
)
AT_REFERENCE_RE = re.compile(r"(?<![\w@])@((?:references|scripts|assets)/[A-Za-z0-9._/\\-]+)")
MARKDOWN_LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")
PLACEHOLDER_RE = re.compile(
    r"\[TO" + r"DO(?:\]|:)|\bTO" + r"DO\s*:|your " + "logic here|replace with " + "actual",
    re.IGNORECASE,
)
HISTORY_RE = re.compile(
    r"^#{1,4}\s*(?:changelog|change log|更新记录|变更记录)\s*$",
    re.IGNORECASE | re.MULTILINE,
)
STATE_MARKER_RE = re.compile(
    r"[（(](?:已调整|已验证|已修复|\d+\.\d+(?:\.\d+)?\s*版本|updated|fixed|adjusted)[）)]",
    re.IGNORECASE,
)
ABSOLUTE_PATH_RE = re.compile(
    r"(?:[A-Za-z]:[\\/]" + "Users" + r"[\\/]|/" + "Users" + r"/|/" + "home" + r"/|/" + "tmp" + r"/)"
)
SECRET_RE = re.compile(
    r"AKIA[0-9A-Z]{16}|-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----|"
    r"\b(?:sk|ghp|github_pat)_[A-Za-z0-9_-]{16,}\b"
)
ENCODED_BLOB_RE = re.compile(r"^[A-Za-z0-9+/=_-]{160,}$")

TEXT_SUFFIXES = {
    ".md", ".txt", ".py", ".pyw", ".json", ".yaml", ".yml", ".toml",
    ".ini", ".cfg", ".csv", ".tsv", ".sh", ".ps1", ".bat", ".cmd",
    ".js", ".mjs", ".cjs", ".html", ".htm", ".xhtml", ".svg",
}
PYTHON_SUFFIXES = {".py", ".pyw"}
SHELL_SCRIPT_SUFFIXES = {
    ".sh", ".bash", ".zsh", ".ksh", ".ps1", ".bat", ".cmd", ".command", ".vbs", ".wsf",
}
TEXT_SCRIPT_SUFFIXES = SHELL_SCRIPT_SUFFIXES
JS_SCRIPT_SUFFIXES = {".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx"}
MARKUP_SUFFIXES = {".html", ".htm", ".xhtml", ".xht", ".svg"}
# Inert data/media types are excluded from executable surface scanning.
INERT_SUFFIXES = {
    ".md", ".txt", ".json", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".csv", ".tsv",
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".ico", ".avif",
    ".pdf", ".woff", ".woff2", ".ttf", ".otf", ".eot",
    ".zip", ".gz", ".tar", ".mp3", ".mp4", ".mov", ".webm", ".lock", ".map",
}
HTML_REMOTE_SCRIPT_RE = re.compile(
    r"<script\b[^>]*\bsrc\s*=\s*[\"']\s*([^\"'>]+?)\s*[\"']", re.IGNORECASE
)
HTML_INLINE_SCRIPT_RE = re.compile(
    r"<script\b(?![^>]*\bsrc\s*=)[^>]*>(.*?)</script\s*>", re.IGNORECASE | re.DOTALL
)
HTML_REMOTE_STYLE_RE = re.compile(
    r"<link\b[^>]*\bhref\s*=\s*[\"']\s*(https?://[^\"'>]+?)\s*[\"'][^>]*>", re.IGNORECASE
)
TRUSTED_DOWNGRADE_CATEGORIES = {"network", "subprocess", "subprocess_or_native"}
EXCLUDED_DIRS = {
    ".git", ".hg", ".svn", "__pycache__", "node_modules", ".venv", "venv",
    ".pytest_cache", ".mypy_cache", ".ruff_cache", "dist",
}
EXCLUDED_FILES = {".DS_Store", "Thumbs.db"}
EXCLUDED_SUFFIXES = {".pyc", ".pyo", ".tmp", ".swp", ".swo"}
WINDOWS_RESERVED = {
    "CON", "PRN", "AUX", "NUL", "CLOCK$",
    *(f"COM{index}" for index in range(1, 10)),
    *(f"LPT{index}" for index in range(1, 10)),
}
MAX_FILES = 2000
MAX_SINGLE_FILE_BYTES = 50 * 1024 * 1024
MAX_TOTAL_BYTES = 100 * 1024 * 1024
REPARSE_ATTRIBUTE = 0x400

EVIDENCE_LABELS = {"verified", "partial", "inferred", "unverified"}

PLATFORMS: dict[str, dict[str, Any]] = {
    "generic": {
        "install_root": None,
        "state_dir": (".skill-engineer",),
        "require_agent_created": False,
        "require_version": False,
    },
    "claude": {
        "install_root": (".claude", "skills"),
        "state_dir": (".skill-engineer",),
        "require_agent_created": False,
        "require_version": False,
    },
    "cursor": {
        "install_root": (".cursor", "skills"),
        "state_dir": (".skill-engineer",),
        "require_agent_created": False,
        "require_version": False,
    },
    "codex": {
        "install_root": (".codex", "skills"),
        "state_dir": (".skill-engineer",),
        "require_agent_created": False,
        "require_version": False,
    },
    "antigravity": {
        "install_root": (".gemini", "antigravity", "skills"),
        "state_dir": (".skill-engineer",),
        "require_agent_created": False,
        "require_version": False,
    },
    "workbuddy": {
        "install_root": (".workbuddy", "skills"),
        "state_dir": (".workbuddy", ".skill-engineer"),
        "require_agent_created": True,
        "require_version": True,
    },
}
PLATFORM_CHOICES = tuple(PLATFORMS.keys())

DEPENDENCY_KIT_DIR = ("assets", "dependency-kit")

# Audit baseline for the bundled dependency-kit templates.
# Any edit to those files must update both this table and checksums.txt.
DEPENDENCY_KIT_BASELINE: dict[str, str] = {
    "check_environment.py": "1dee06e32718ec1bfb9710d8ae70494cfbb8bba05def47e99e98935c6ad5413a",
    "probe-results.schema.json": "4fe437683eb0d0d41cde4b2a9dd67cc89f485206f1a18768f63156989fd42326",
    "skill-dependencies.schema.json": "542e8b9340d894f4f42f464b214b98ac0b82313ac456d50eafc0122ced65b569",
}


@dataclass(frozen=True)
class Issue:
    code: str
    path: str
    line: int | None
    message: str
    severity: str = "error"


@dataclass(frozen=True)
class Capability:
    category: str
    path: str
    line: int | None
    detail: str
    severity: str


def write_utf8_lf(path: Path, text: str) -> None:
    """Write UTF-8 text with LF newlines on Python 3.9+ (avoids Path.write_text newline arg)."""
    with open(path, "w", encoding="utf-8", newline="\n") as stream:
        stream.write(text)


def emit(payload: dict[str, Any], *, error: bool = False) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2), file=sys.stderr if error else sys.stdout)


def fail(message: str, code: int = 2) -> int:
    emit({"ok": False, "error": message}, error=True)
    return code


def platform_policy(platform: str) -> dict[str, Any]:
    if platform not in PLATFORMS:
        raise ValueError(f"Unsupported platform '{platform}'; choose from {', '.join(PLATFORM_CHOICES)}")
    return PLATFORMS[platform]


def parse_scalar(raw: str) -> Any:
    value = raw.strip()
    if not value:
        return ""
    if value.startswith('"') and value.endswith('"'):
        return json.loads(value)
    if value.startswith("'") and value.endswith("'"):
        return ast.literal_eval(value)
    lowered = value.lower()
    if lowered == "true":
        return True
    if lowered == "false":
        return False
    return value


def _fold_block_lines(block_lines: list[str], style: str) -> str:
    """Fold or preserve indented YAML block scalar lines (supports >, >-, |, |-)."""
    if style.startswith("|"):
        return "\n".join(block_lines)
    # Folded style (> / >-): join consecutive non-empty lines with spaces, preserve blank-line breaks.
    paragraphs: list[str] = []
    current: list[str] = []
    for line in block_lines:
        if not line.strip():
            if current:
                paragraphs.append(" ".join(current))
                current = []
            paragraphs.append("")
        else:
            current.append(line.strip())
    if current:
        paragraphs.append(" ".join(current))
    return "\n".join(paragraphs)


def parse_frontmatter(text: str) -> tuple[dict[str, Any], str, list[Issue]]:
    """Parse AgentSkills YAML frontmatter (flat keys, >/| multiline scalars, 1-level metadata map)."""
    lines = text.splitlines()
    issues: list[Issue] = []
    if not lines or lines[0].strip() != "---":
        return {}, text, [Issue("frontmatter_missing", "SKILL.md", 1, "SKILL.md must start with YAML frontmatter (---)")]
    end = next((index for index in range(1, len(lines)) if lines[index].strip() == "---"), None)
    if end is None:
        return {}, "", [Issue("frontmatter_unclosed", "SKILL.md", 1, "YAML frontmatter is missing its closing --- delimiter")]

    metadata: dict[str, Any] = {}
    index = 1
    while index < end:
        line = lines[index]
        if not line.strip() or line.lstrip().startswith("#"):
            index += 1
            continue
        if line[0] in (" ", "\t"):
            issues.append(Issue("frontmatter_invalid", "SKILL.md", index + 1, "Unexpected indentation outside a block scalar or mapping"))
            index += 1
            continue
        if ":" not in line:
            issues.append(Issue("frontmatter_invalid", "SKILL.md", index + 1, "Frontmatter entries must use key: value syntax"))
            index += 1
            continue
        key, raw = line.split(":", 1)
        key = key.strip()
        if not key:
            issues.append(Issue("frontmatter_invalid", "SKILL.md", index + 1, "Frontmatter key cannot be empty"))
            index += 1
            continue
        if key in metadata:
            issues.append(Issue("frontmatter_duplicate", "SKILL.md", index + 1, f"Duplicate frontmatter key: {key}"))
            index += 1
            continue
        stripped = raw.strip()
        if stripped in (">", ">-", "|", "|-"):
            block_lines: list[str] = []
            j = index + 1
            base_indent: int | None = None
            while j < end:
                nxt = lines[j]
                if not nxt.strip():
                    block_lines.append("")
                    j += 1
                    continue
                indent = len(nxt) - len(nxt.lstrip(" "))
                if indent == 0:
                    break
                if base_indent is None:
                    base_indent = indent
                block_lines.append(nxt[base_indent:] if len(nxt) >= base_indent else nxt.lstrip(" "))
                j += 1
            while block_lines and block_lines[-1] == "":
                block_lines.pop()
            value = _fold_block_lines(block_lines, stripped)
            if not stripped.endswith("-"):
                value = value + "\n" if value else ""
            metadata[key] = value
            index = j
            continue
        if stripped == "":
            # Support 1-level nested mapping (e.g., AgentSkills `metadata:`).
            nested: dict[str, Any] = {}
            j = index + 1
            saw_nested = False
            while j < end:
                nxt = lines[j]
                if not nxt.strip() or nxt.lstrip().startswith("#"):
                    j += 1
                    continue
                indent = len(nxt) - len(nxt.lstrip(" "))
                if indent == 0:
                    break
                saw_nested = True
                if ":" not in nxt:
                    issues.append(Issue("frontmatter_invalid", "SKILL.md", j + 1, f"Nested entry under '{key}' must use key: value syntax"))
                    j += 1
                    continue
                sub_key, sub_raw = nxt.strip().split(":", 1)
                sub_key = sub_key.strip()
                if sub_key in nested:
                    issues.append(Issue("frontmatter_duplicate", "SKILL.md", j + 1, f"Duplicate nested key '{key}.{sub_key}'"))
                else:
                    try:
                        nested[sub_key] = parse_scalar(sub_raw)
                    except (ValueError, SyntaxError) as exc:
                        issues.append(Issue("frontmatter_value", "SKILL.md", j + 1, f"Cannot parse '{key}.{sub_key}': {exc}"))
                j += 1
            metadata[key] = nested if saw_nested else ""
            index = j
            continue
        try:
            metadata[key] = parse_scalar(raw)
        except (ValueError, SyntaxError) as exc:
            issues.append(Issue("frontmatter_value", "SKILL.md", index + 1, f"Cannot parse field '{key}': {exc}"))
        index += 1
    return metadata, "\n".join(lines[end + 1 :]), issues


def relative(path: Path, root: Path) -> str:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return str(path)


def within(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def is_link_like(path: Path) -> bool:
    if path.is_symlink():
        return True
    junction = getattr(path, "is_junction", None)
    if callable(junction) and junction():
        return True
    try:
        attributes = getattr(os.lstat(path), "st_file_attributes", 0)
    except OSError:
        return False
    return bool(attributes & REPARSE_ATTRIBUTE)


def iter_entries(root: Path) -> Iterable[Path]:
    stack = [root]
    while stack:
        current = stack.pop()
        entries = sorted(os.scandir(current), key=lambda item: item.name)
        for entry in entries:
            path = Path(entry.path)
            yield path
            if entry.is_dir(follow_symlinks=False) and not is_link_like(path):
                stack.append(path)


def iter_files(root: Path) -> Iterable[Path]:
    for path in iter_entries(root):
        if path.is_file() and not is_link_like(path):
            yield path


def line_number(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1


def clean_markdown_target(raw: str) -> str:
    target = raw.strip()
    if target.startswith("<") and ">" in target:
        target = target[1 : target.index(">")]
    elif " " in target:
        target = target.split(None, 1)[0]
    return target.split("#", 1)[0].split("?", 1)[0].strip()


def validate_reference(root: Path, source: Path, target: str, line: int) -> Issue | None:
    if not target or target.startswith("#") or re.match(r"^(?:https?|mailto|tel|data):", target, re.I):
        return None
    candidate = (source.parent / target).resolve(strict=False)
    if not within(candidate, root):
        return Issue("reference_escape", relative(source, root), line, f"Reference escapes Skill directory: {target}")
    if not candidate.exists():
        return Issue("dead_reference", relative(source, root), line, f"Referenced target does not exist: {target}")
    return None


def validate_dependency_manifest(root: Path) -> list[Issue]:
    manifest_path = root / "skill-dependencies.json"
    if not manifest_path.exists():
        return []
    issues: list[Issue] = []
    display = "skill-dependencies.json"
    if is_link_like(manifest_path) or not manifest_path.is_file():
        return [Issue("dependency_manifest", display, None, "Dependency manifest must be a regular JSON file")]
    try:
        raw = manifest_path.read_text(encoding="utf-8-sig")
        data = json.loads(raw)
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        return [Issue("dependency_manifest", display, None, f"Could not parse dependency manifest: {exc}")]
    if SECRET_RE.search(raw):
        issues.append(Issue("dependency_secret", display, None, "Dependency manifest appears to contain a real credential"))
    if not isinstance(data, dict) or data.get("schema_version") != "1":
        issues.append(Issue("dependency_schema", display, None, "schema_version must be the string '1'"))
        return issues
    top_allowed = {"schema_version", "capabilities", "dependencies", "functional_degradations"}
    dependency_allowed = {"id", "type", "required", "auth_type", "capabilities", "checks", "setup", "degradation"}
    check_allowed = {
        "id", "type", "required", "target", "command", "min_version",
        "name", "path", "field", "server", "url", "method", "expected_status",
    }
    setup_allowed = {
        "official_home_url", "official_docs_url", "download_url", "login_url",
        "credential_url", "console_path", "scopes", "credential_storage", "steps",
        "verify", "rotate_or_revoke", "security", "verified_at", "applies_to_version",
    }
    degradation_allowed = {
        "capability", "trigger", "fallback", "user_input",
        "limitations", "evidence_label", "recovery", "stop_condition",
    }
    if set(data) - top_allowed:
        issues.append(Issue("dependency_unknown_field", display, None, f"Unknown top-level fields: {sorted(set(data) - top_allowed)}"))
    capabilities = data.get("capabilities")
    if not isinstance(capabilities, list) or not capabilities or not all(isinstance(item, str) and item.strip() for item in capabilities):
        issues.append(Issue("capabilities", display, None, "capabilities must be a non-empty array of strings"))
        declared_capabilities: set[str] = set()
    else:
        declared_capabilities = set(capabilities)
        if len(declared_capabilities) != len(capabilities):
            issues.append(Issue("capabilities_duplicate", display, None, "capabilities must not contain duplicates"))
    degradation_fields = (
        "capability", "trigger", "fallback", "user_input",
        "limitations", "evidence_label", "recovery", "stop_condition",
    )
    functional = data.get("functional_degradations")
    covered: set[str] = set()
    if not isinstance(functional, list) or not functional:
        issues.append(Issue("functional_degradations", display, None, "functional_degradations must be a non-empty array"))
    else:
        for index, item in enumerate(functional):
            prefix = f"functional_degradations[{index}]"
            if not isinstance(item, dict) or set(item) - degradation_allowed:
                issues.append(Issue("functional_degradation_item", display, None, f"{prefix} must be an object without unknown fields"))
                continue
            for field_name in degradation_fields:
                if not isinstance(item.get(field_name), str) or (field_name != "user_input" and not item[field_name].strip()):
                    issues.append(Issue("functional_degradation_field", display, None, f"{prefix}.{field_name} is required"))
            if item.get("evidence_label") not in EVIDENCE_LABELS:
                issues.append(
                    Issue(
                        "functional_degradation_label",
                        display,
                        None,
                        f"{prefix}.evidence_label must be one of {sorted(EVIDENCE_LABELS)}",
                    )
                )
            if isinstance(item.get("capability"), str):
                covered.add(item["capability"])
    if declared_capabilities - covered:
        issues.append(Issue("functional_degradation_coverage", display, None, f"Capabilities missing functional degradation: {sorted(declared_capabilities - covered)}"))
    if covered - declared_capabilities:
        issues.append(Issue("functional_degradation_unknown", display, None, f"Functional degradation references undeclared capabilities: {sorted(covered - declared_capabilities)}"))
    dependencies = data.get("dependencies")
    if not isinstance(dependencies, list):
        issues.append(Issue("dependency_list", display, None, "dependencies must be an array"))
        dependencies = []
    seen: set[str] = set()
    allowed_types = {"mcp", "cli", "api", "account", "local-tool", "runtime", "model", "network", "permission"}
    allowed_auth = {"none", "browser-login", "token", "api-key", "oauth", "service-account"}
    allowed_checks = {"cli", "cli_probe", "env", "file", "json_field", "mcp", "mcp_probe", "auth_probe", "python", "url"}
    guide_urls: set[str] = set()
    for index, dependency in enumerate(dependencies):
        prefix = f"dependencies[{index}]"
        if not isinstance(dependency, dict) or set(dependency) - dependency_allowed:
            issues.append(Issue("dependency_item", display, None, f"{prefix} must be an object without unknown fields"))
            continue
        dependency_id = dependency.get("id")
        if not isinstance(dependency_id, str) or not NAME_RE.fullmatch(dependency_id) or dependency_id in seen:
            issues.append(Issue("dependency_id", display, None, f"{prefix}.id must be unique and kebab-case"))
        else:
            seen.add(dependency_id)
        if dependency.get("type") not in allowed_types:
            issues.append(Issue("dependency_type", display, None, f"{prefix}.type is invalid"))
        if dependency.get("auth_type") not in allowed_auth:
            issues.append(Issue("dependency_auth_type", display, None, f"{prefix}.auth_type is invalid"))
        if not isinstance(dependency.get("required"), bool):
            issues.append(Issue("dependency_required", display, None, f"{prefix}.required must be a boolean"))
        dependency_capabilities = dependency.get("capabilities")
        if not isinstance(dependency_capabilities, list) or not dependency_capabilities:
            issues.append(Issue("dependency_capabilities", display, None, f"{prefix}.capabilities must be a non-empty array"))
        elif set(dependency_capabilities) - declared_capabilities:
            issues.append(Issue("dependency_capability_unknown", display, None, f"{prefix} references undeclared capabilities"))
        checks = dependency.get("checks")
        check_types: set[str] = set()
        required_check_count = 0
        if not isinstance(checks, list) or not checks:
            issues.append(Issue("dependency_checks", display, None, f"{prefix}.checks must be a non-empty array"))
        else:
            for check_index, check in enumerate(checks):
                check_prefix = f"{prefix}.checks[{check_index}]"
                if not isinstance(check, dict) or check.get("type") not in allowed_checks or set(check) - check_allowed:
                    issues.append(Issue("dependency_check", display, None, f"{check_prefix} has invalid type or unknown fields"))
                    continue
                check_types.add(check["type"])
                if not isinstance(check.get("id"), str) or not check["id"].strip():
                    issues.append(Issue("dependency_check_id", display, None, f"{check_prefix}.id is required"))
                if not isinstance(check.get("required"), bool):
                    issues.append(Issue("dependency_check_required", display, None, f"{check_prefix}.required must be a boolean"))
                elif check["required"]:
                    required_check_count += 1
                if check.get("type") in {"auth_probe", "mcp_probe", "cli_probe"}:
                    if not isinstance(check.get("target"), str) or not check["target"].strip():
                        issues.append(Issue("dependency_probe_target", display, None, f"{check_prefix}.target is required"))
                    if check.get("required") is not True:
                        issues.append(Issue("dependency_probe_required", display, None, f"Probe check {check_prefix} must have required=true"))
                if check.get("type") == "cli":
                    command = str(check.get("command", ""))
                    if not command or Path(command).name != command or "/" in command or "\\" in command or "version_args" in check or not re.fullmatch(r"[A-Za-z0-9._-]+", command):
                        issues.append(Issue("dependency_cli_command", display, None, f"{check_prefix} may only check a safe CLI executable name"))
                if check.get("min_version") and not re.fullmatch(r"(?:0|[1-9][0-9]{0,5})(?:\.(?:0|[1-9][0-9]{0,5})){0,2}", str(check["min_version"])):
                    issues.append(Issue("dependency_check_version", display, None, f"{check_prefix}.min_version is invalid"))
                if any(field_name in check for field_name in ("auth_env", "auth_header", "auth_scheme")):
                    issues.append(Issue("dependency_probe_secret", display, None, f"{check_prefix} must not transmit credentials to a manifest URL"))
        if dependency.get("required") is True and required_check_count == 0:
            issues.append(Issue("dependency_required_check", display, None, f"Required dependency {prefix} needs at least one required check"))
        setup = dependency.get("setup")
        if not isinstance(setup, dict) or set(setup) - setup_allowed:
            issues.append(Issue("dependency_setup", display, None, f"{prefix}.setup must be an object without unknown fields"))
        else:
            required_setup = (
                "official_home_url", "official_docs_url", "steps",
                "verify", "security", "verified_at", "applies_to_version",
            )
            for field_name in required_setup:
                value = setup.get(field_name)
                if field_name == "steps":
                    valid = isinstance(value, list) and bool(value)
                else:
                    valid = isinstance(value, str) and bool(value.strip())
                if not valid:
                    issues.append(Issue("dependency_setup_field", display, None, f"{prefix}.setup.{field_name} is required"))
            for field_name in ("official_home_url", "official_docs_url", "download_url", "login_url", "credential_url"):
                value = setup.get(field_name)
                if value is not None:
                    if not isinstance(value, str) or not value.startswith("https://"):
                        issues.append(Issue("dependency_url", display, None, f"{prefix}.setup.{field_name} must be an HTTPS URL"))
                    else:
                        guide_urls.add(value)
            if isinstance(setup.get("verified_at"), str) and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", setup["verified_at"]):
                issues.append(Issue("dependency_verified_at", display, None, f"{prefix}.setup.verified_at must use YYYY-MM-DD"))
            auth_type = dependency.get("auth_type")
            if auth_type != "none":
                for field_name in ("login_url", "console_path", "credential_storage", "rotate_or_revoke"):
                    value = setup.get(field_name)
                    valid = isinstance(value, list) and bool(value) if field_name == "console_path" else isinstance(value, str) and bool(value.strip())
                    if not valid:
                        issues.append(Issue("dependency_auth_setup", display, None, f"{prefix}.setup.{field_name} is required for authenticated dependencies"))
            if auth_type in {"token", "api-key", "oauth", "service-account"}:
                for field_name in ("credential_url", "scopes"):
                    value = setup.get(field_name)
                    valid = isinstance(value, list) and bool(value) if field_name == "scopes" else isinstance(value, str) and value.startswith("https://")
                    if not valid:
                        issues.append(Issue("dependency_credential_setup", display, None, f"{prefix}.setup.{field_name} is required for credentialed dependencies"))
            if auth_type != "none" and "auth_probe" not in check_types:
                issues.append(Issue("dependency_auth_probe", display, None, f"Authenticated dependency {prefix} must include auth_probe"))
            if dependency.get("type") == "mcp" and not {"mcp", "mcp_probe"} <= check_types:
                issues.append(Issue("dependency_mcp_probe", display, None, f"MCP dependency {prefix} must include both mcp and mcp_probe"))
            if dependency.get("type") == "cli" and not {"cli", "cli_probe"} <= check_types:
                issues.append(Issue("dependency_cli_probe", display, None, f"CLI dependency {prefix} must include both cli and cli_probe"))
            if dependency.get("type") == "api" and not ({"url", "auth_probe"} & check_types):
                issues.append(Issue("dependency_api_probe", display, None, f"API dependency {prefix} must include url or auth_probe"))
        degradation = dependency.get("degradation")
        if not isinstance(degradation, list) or not degradation:
            issues.append(Issue("dependency_degradation", display, None, f"{prefix}.degradation must be a non-empty array"))
        else:
            dependency_degradation_capabilities: set[str] = set()
            for degradation_index, item in enumerate(degradation):
                degradation_prefix = f"{prefix}.degradation[{degradation_index}]"
                if not isinstance(item, dict) or set(item) - degradation_allowed:
                    issues.append(Issue("dependency_degradation_item", display, None, f"{degradation_prefix} must be an object without unknown fields"))
                    continue
                for field_name in degradation_fields:
                    if not isinstance(item.get(field_name), str) or (field_name != "user_input" and not item[field_name].strip()):
                        issues.append(Issue("dependency_degradation_field", display, None, f"{degradation_prefix}.{field_name} is required"))
                if item.get("evidence_label") not in EVIDENCE_LABELS:
                    issues.append(
                        Issue(
                            "dependency_degradation_label",
                            display,
                            None,
                            f"{degradation_prefix}.evidence_label must be one of {sorted(EVIDENCE_LABELS)}",
                        )
                    )
                if isinstance(item.get("capability"), str):
                    dependency_degradation_capabilities.add(item["capability"])
            if isinstance(dependency_capabilities, list):
                if dependency_degradation_capabilities - set(dependency_capabilities):
                    issues.append(Issue("dependency_degradation_unknown", display, None, f"{prefix}.degradation references unmapped capabilities"))
                if set(dependency_capabilities) - dependency_degradation_capabilities:
                    issues.append(Issue("dependency_degradation_missing", display, None, f"{prefix}.capabilities has entries without degradation rules"))
    checker = root / "scripts" / "check_environment.py"
    guide = root / "references" / "setup-guide.md"
    if not checker.is_file() or is_link_like(checker):
        issues.append(Issue("dependency_checker", "scripts/check_environment.py", None, "Dependency-aware Skill must include scripts/check_environment.py"))
    if not guide.is_file() or is_link_like(guide):
        issues.append(Issue("dependency_guide", "references/setup-guide.md", None, "Dependency-aware Skill must include references/setup-guide.md"))
    else:
        try:
            guide_text = guide.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeError):
            guide_text = ""
        if len(guide_text.strip()) < 200:
            issues.append(Issue("dependency_guide_depth", "references/setup-guide.md", None, "Setup guide is too short; cover install, auth, scopes, storage, verify, rotation, and revocation"))
        for dependency_id in seen:
            if dependency_id not in guide_text:
                issues.append(Issue("dependency_guide_coverage", "references/setup-guide.md", None, f"Setup guide does not cover dependency '{dependency_id}'"))
        for url in guide_urls:
            if url not in guide_text:
                issues.append(Issue("dependency_guide_url", "references/setup-guide.md", None, f"Setup guide is missing official URL from manifest: {url}"))
    return issues


def validate_skill(
    skill_dir: Path,
    *,
    require_agent_created: bool = False,
    require_version: bool = False,
) -> list[Issue]:
    root = skill_dir.expanduser()
    issues: list[Issue] = []
    if is_link_like(root) or not root.is_dir():
        return [Issue("skill_root", str(root), None, "Skill path does not exist, is not a directory, or is a link/reparse point")]
    root = root.resolve()
    skill_file = root / "SKILL.md"
    if not skill_file.is_file() or is_link_like(skill_file):
        return [Issue("skill_file", "SKILL.md", None, "Missing regular file SKILL.md")]
    try:
        skill_text = skill_file.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError) as exc:
        return [Issue("skill_read", "SKILL.md", None, f"Could not read SKILL.md: {exc}")]

    metadata, body, fm_issues = parse_frontmatter(skill_text)
    issues.extend(fm_issues)
    name = metadata.get("name")
    description = metadata.get("description")
    version = metadata.get("version")
    if not isinstance(name, str) or not NAME_RE.fullmatch(name) or len(name) > 64:
        issues.append(Issue("name", "SKILL.md", None, "name must be 1-64 chars of kebab-case"))
    elif name != root.name:
        issues.append(Issue("name_directory", "SKILL.md", None, f"name {name!r} does not match directory name {root.name!r}"))
    if not isinstance(description, str) or len(description.strip()) < 20 or len(description.strip()) > 1024:
        issues.append(Issue("description", "SKILL.md", None, "description must be 20-1024 chars"))
    if version is not None and str(version) != "":
        if not isinstance(version, str) or not VERSION_RE.fullmatch(version):
            issues.append(Issue("version", "SKILL.md", None, "version must be strict SemVer MAJOR.MINOR.PATCH (no leading zeros, max 6 digits per segment)"))
    elif require_version:
        issues.append(Issue("version", "SKILL.md", None, "version is required for the selected platform"))
    if require_agent_created and metadata.get("agent_created") is not True:
        issues.append(Issue("agent_created", "SKILL.md", None, "agent_created: true is required for the selected platform"))
    if not body.strip():
        issues.append(Issue("body_empty", "SKILL.md", None, "SKILL.md body cannot be empty"))
    if len(body.splitlines()) > 500:
        issues.append(Issue("body_length", "SKILL.md", None, "SKILL.md body exceeds 500 lines"))

    entry_count = 0
    total_bytes = 0
    try:
        for path in iter_entries(root):
            entry_count += 1
            if entry_count > MAX_FILES:
                issues.append(Issue("file_count", ".", None, f"Entry count exceeds {MAX_FILES}"))
                break
            if is_link_like(path):
                issues.append(Issue("link_like", relative(path, root), None, "Symlinks, junctions, and reparse points are disallowed inside a Skill package"))
            elif path.is_file():
                size = path.stat().st_size
                total_bytes += size
                if size > MAX_SINGLE_FILE_BYTES:
                    issues.append(Issue("file_size", relative(path, root), None, "Single file exceeds 50MB"))
                if total_bytes > MAX_TOTAL_BYTES:
                    issues.append(Issue("package_size", ".", None, "Uncompressed package size exceeds 100MB"))
                    break
    except OSError as exc:
        issues.append(Issue("walk_error", ".", None, f"Could not traverse package: {exc}"))

    try:
        files = list(iter_files(root))
    except OSError as exc:
        files = []
        issues.append(Issue("walk_error", ".", None, f"Could not enumerate package files: {exc}"))
    for path in files:
        display = relative(path, root)
        if path.suffix.lower() not in TEXT_SUFFIXES:
            continue
        try:
            text = path.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeError) as exc:
            issues.append(Issue("text_read", display, None, f"Could not read as UTF-8: {exc}"))
            continue
        for match in PLACEHOLDER_RE.finditer(text):
            issues.append(Issue("placeholder", display, line_number(text, match.start()), "Placeholder content detected"))
        for match in STATE_MARKER_RE.finditer(text):
            issues.append(Issue("state_marker", display, line_number(text, match.start()), "Inline edit/version state marker detected"))
        if HISTORY_RE.search(text):
            issues.append(Issue("history_section", display, None, "Changelog or change-history section detected"))
        for index, line in enumerate(text.splitlines(), 1):
            if ABSOLUTE_PATH_RE.search(line):
                issues.append(Issue("absolute_path", display, index, "Hardcoded user/system absolute path detected"))
        if path.suffix.lower() == ".md":
            for match in MARKDOWN_LINK_RE.finditer(text):
                target = clean_markdown_target(match.group(1))
                issue = validate_reference(root, path, target, line_number(text, match.start()))
                if issue:
                    issues.append(issue)
            for match in AT_REFERENCE_RE.finditer(text):
                target = match.group(1).replace("\\", "/")
                if path != skill_file:
                    issues.append(Issue("nested_reference", display, line_number(text, match.start()), "Loading @references are only allowed in top-level SKILL.md"))
                issue = validate_reference(root, path, target, line_number(text, match.start()))
                if issue:
                    issues.append(issue)
        if display.startswith("scripts/") and path.suffix.lower() in PYTHON_SUFFIXES:
            try:
                compile(path.read_bytes(), str(path), "exec")
            except SyntaxError as exc:
                issues.append(Issue("python_syntax", display, exc.lineno, exc.msg))
            except (OSError, UnicodeError, ValueError) as exc:
                issues.append(Issue("python_read", display, None, str(exc)))

    issues.extend(validate_dependency_manifest(root))
    unique = {(item.code, item.path, item.line, item.message): item for item in issues}
    return sorted(unique.values(), key=lambda item: (item.path, item.line or 0, item.code))


def command_validate(args: argparse.Namespace) -> int:
    policy = platform_policy(args.platform)
    require_agent = False if args.packaged else policy["require_agent_created"]
    require_version = policy["require_version"]
    issues = validate_skill(
        args.skill_dir,
        require_agent_created=require_agent,
        require_version=require_version,
    )
    emit(
        {
            "ok": not issues,
            "platform": args.platform,
            "skill_dir": str(args.skill_dir),
            "issues": [asdict(item) for item in issues],
        }
    )
    return 1 if issues else 0


def excluded(relative_path: Path) -> bool:
    return (
        any(part in EXCLUDED_DIRS for part in relative_path.parts)
        or relative_path.name in EXCLUDED_FILES
        or relative_path.suffix.lower() in EXCLUDED_SUFFIXES
    )


def copy_snapshot(source: Path, destination: Path) -> tuple[int, int]:
    if is_link_like(source) or not source.is_dir():
        raise ValueError(f"Source directory is invalid or is a link/reparse point: {source}")
    source = source.resolve()
    source_digest_before = tree_digest(source, skip_excluded=True)
    destination.mkdir(parents=True, exist_ok=False)
    file_count = 0
    total_bytes = 0

    def copy_dir(src: Path, dst: Path) -> None:
        nonlocal file_count, total_bytes
        if is_link_like(src) or not within(src.resolve(strict=True), source):
            raise ValueError(f"Directory became a link or escaped source during copy: {src}")
        for entry in sorted(os.scandir(src), key=lambda item: item.name):
            src_path = Path(entry.path)
            if entry.name in EXCLUDED_DIRS or entry.name in EXCLUDED_FILES or src_path.suffix.lower() in EXCLUDED_SUFFIXES:
                continue
            if is_link_like(src_path):
                raise ValueError(f"Refusing to copy link, junction, or reparse point: {src_path}")
            dst_path = dst / entry.name
            if entry.is_dir(follow_symlinks=False):
                dst_path.mkdir()
                copy_dir(src_path, dst_path)
                continue
            if not entry.is_file(follow_symlinks=False):
                raise ValueError(f"Refusing to copy non-regular file: {src_path}")
            size = src_path.stat().st_size
            file_count += 1
            total_bytes += size
            if file_count > MAX_FILES or size > MAX_SINGLE_FILE_BYTES or total_bytes > MAX_TOTAL_BYTES:
                raise ValueError("Package exceeds file count or size limit")
            flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
            fd = os.open(src_path, flags)
            try:
                with os.fdopen(fd, "rb", closefd=True) as source_file, open(dst_path, "xb") as target_file:
                    shutil.copyfileobj(source_file, target_file, length=1024 * 1024)
            except BaseException:
                try:
                    os.close(fd)
                except OSError:
                    pass
                raise
            shutil.copystat(src_path, dst_path, follow_symlinks=False)

    copy_dir(source, destination)
    source_digest_after = tree_digest(source, skip_excluded=True)
    snapshot_digest = tree_digest(destination, skip_excluded=True)
    if source_digest_before != source_digest_after or source_digest_after != snapshot_digest:
        raise ValueError("Source directory changed during copy; snapshot rejected")
    return file_count, total_bytes


def tree_digest(root: Path, *, skip_excluded: bool = False) -> str:
    digest = hashlib.sha256()
    files = sorted(iter_files(root), key=lambda item: item.relative_to(root).as_posix())
    for path in files:
        relative_path = path.relative_to(root)
        if skip_excluded and excluded(relative_path):
            continue
        rel = relative_path.as_posix().encode("utf-8")
        content_digest = hashlib.sha256()
        size = 0
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                size += len(chunk)
                content_digest.update(chunk)
        digest.update(b"F")
        digest.update(len(rel).to_bytes(4, "big"))
        digest.update(rel)
        digest.update(size.to_bytes(8, "big"))
        digest.update(content_digest.digest())
    return digest.hexdigest()


def command_render(args: argparse.Namespace) -> int:
    if not args.requirements_confirmed or not args.write_confirmed:
        return fail("render requires both --requirements-confirmed and --write-confirmed")
    policy = platform_policy(args.platform)
    name = args.name.strip()
    if not NAME_RE.fullmatch(name) or len(name) > 64:
        return fail("name must be 1-64 chars of kebab-case")
    if args.no_version and policy["require_version"]:
        return fail(f"--no-version is not allowed when --platform {args.platform} requires a SemVer version")
    if not args.no_version and not VERSION_RE.fullmatch(args.version):
        return fail("version must be strict SemVer MAJOR.MINOR.PATCH")
    if len(args.description.strip()) < 20 or len(args.description.strip()) > 1024:
        return fail("description must be 20-1024 chars")
    if not args.body_file.is_file() or is_link_like(args.body_file):
        return fail(f"Body file does not exist or is a link: {args.body_file}")
    try:
        body = args.body_file.read_text(encoding="utf-8-sig").strip()
    except (OSError, UnicodeError) as exc:
        return fail(f"Could not read body file: {exc}")
    if not body or body.startswith("---"):
        return fail("Body must be non-empty and must not already include YAML frontmatter")
    if PLACEHOLDER_RE.search(body):
        return fail("Body contains placeholder text")
    output_root = args.output_dir.expanduser()
    if output_root.exists() and is_link_like(output_root):
        return fail("Output parent directory cannot be a link or reparse point")
    output_root.mkdir(parents=True, exist_ok=True)
    output_root = output_root.resolve()
    target = output_root / name
    if target.exists() or is_link_like(target):
        return fail(f"Target already exists; refusing to overwrite: {target}")
    emit_agent_created = bool(args.agent_created or policy["require_agent_created"])
    stage_root = Path(tempfile.mkdtemp(prefix=f".{name}-render-", dir=output_root))
    staged = stage_root / name
    try:
        staged.mkdir()
        frontmatter_lines = [
            "---",
            f"name: {name}",
            f"description: {json.dumps(args.description.strip(), ensure_ascii=False)}",
        ]
        if not args.no_version:
            frontmatter_lines.append(f"version: {args.version}")
        if emit_agent_created:
            frontmatter_lines.append("agent_created: true")
        frontmatter_lines.extend(["---", "", body, ""])
        write_utf8_lf(staged / "SKILL.md", "\n".join(frontmatter_lines))
        if args.resources_dir:
            resources = args.resources_dir.expanduser()
            if is_link_like(resources) or not resources.is_dir():
                return fail("resources-dir must be a regular directory")
            allowed = {"scripts", "references", "assets"}
            for entry in sorted(os.scandir(resources), key=lambda item: item.name):
                if entry.name not in allowed:
                    return fail(f"resources-dir root may only contain scripts, references, and assets: {entry.name}")
                copy_snapshot(Path(entry.path), staged / entry.name)
        issues = validate_skill(
            staged,
            require_agent_created=policy["require_agent_created"],
            require_version=policy["require_version"],
        )
        if issues:
            emit({"ok": False, "error": "Generated Skill failed validation", "issues": [asdict(item) for item in issues]}, error=True)
            return 1
        os.rename(staged, target)
        emit({"ok": True, "skill": name, "platform": args.platform, "path": str(target), "digest": tree_digest(target)})
        return 0
    finally:
        if stage_root.exists():
            shutil.rmtree(stage_root, ignore_errors=True)


def dotted_name(node: ast.AST) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        base = dotted_name(node.value)
        return f"{base}.{node.attr}" if base else node.attr
    return ""


def _collect_os_aliases(tree: ast.AST) -> tuple[set[str], set[str]]:
    """Collect imported aliases for os/posix/nt modules and direct os.replace imports."""
    os_module_aliases: set[str] = set()
    os_replace_aliases: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name in {"os", "posix", "nt"}:
                    os_module_aliases.add(alias.asname or alias.name)
        elif isinstance(node, ast.ImportFrom):
            module = (node.module or "").split(".")[0]
            if module in {"os", "posix", "nt"}:
                for alias in node.names:
                    if alias.name == "replace":
                        os_replace_aliases.add(alias.asname or alias.name)
    return os_module_aliases, os_replace_aliases


def _is_path_replace_call(node: ast.Call) -> bool:
    """Distinguish Path.replace(target) from str.replace(old, new[, count]) strictly by signature."""
    if not isinstance(node.func, ast.Attribute) or node.func.attr != "replace":
        return False
    kw_names = {kw.arg for kw in node.keywords if kw.arg is not None}
    if "target" in kw_names:
        return True
    # Path.replace takes exactly 1 positional argument (target); str.replace takes 2 or 3.
    return len(node.args) == 1 and not kw_names


def scan_python(path: Path, display: str) -> list[Capability]:
    findings: list[Capability] = []
    try:
        text = path.read_text(encoding="utf-8-sig")
        tree = ast.parse(text, filename=str(path))
    except (OSError, UnicodeError, SyntaxError) as exc:
        return [Capability("parse_error", display, getattr(exc, "lineno", None), str(exc), "high")]

    os_module_aliases, os_replace_aliases = _collect_os_aliases(tree)

    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            modules = [alias.name for alias in node.names] if isinstance(node, ast.Import) else [node.module or ""]
            for module in modules:
                root = module.split(".")[0]
                if root in {"requests", "httpx", "aiohttp", "urllib", "socket", "http", "ftplib", "smtplib"}:
                    findings.append(Capability("network", display, node.lineno, f"Imports network module: {module}", "high"))
                if root in {"subprocess", "pty", "ctypes"}:
                    findings.append(Capability("subprocess_or_native", display, node.lineno, f"Imports process/native module: {module}", "high"))
                if root in {"base64", "marshal", "pickle", "dill"}:
                    findings.append(Capability("dynamic_or_encoded", display, node.lineno, f"Imports encoding/deserialization module: {module}", "medium"))
        if isinstance(node, ast.Call):
            name = dotted_name(node.func)
            if name in {"eval", "exec", "builtins.eval", "builtins.exec", "__import__"}:
                findings.append(Capability("dynamic_execution", display, node.lineno, f"Dynamic execution or import: {name}", "high"))
            if name in {"os.system", "os.popen", "subprocess.run", "subprocess.Popen", "subprocess.call", "subprocess.check_output"}:
                findings.append(Capability("subprocess", display, node.lineno, f"Subprocess call: {name}", "high"))

            delete_names = {"unlink", "remove", "rmdir", "rmtree", "removedirs"}
            if name in delete_names or any(name.endswith(f".{item}") for item in delete_names):
                findings.append(Capability("file_delete", display, node.lineno, f"File deletion: {name}", "high"))

            # Detect os.replace (including aliases like `import os as _os` and `from os import replace as r`).
            if isinstance(node.func, ast.Name) and node.func.id in os_replace_aliases:
                findings.append(Capability("file_mutation", display, node.lineno, f"File replace via os import: {node.func.id}", "medium"))
            elif isinstance(node.func, ast.Attribute) and node.func.attr == "replace":
                base_name = node.func.value.id if isinstance(node.func.value, ast.Name) else ""
                if base_name in os_module_aliases:
                    findings.append(Capability("file_mutation", display, node.lineno, f"File write/move: {base_name}.replace", "medium"))
                elif _is_path_replace_call(node):
                    label = name or "*.replace"
                    findings.append(Capability("file_mutation", display, node.lineno, f"File write/move: {label}", "medium"))

            mutation_names = {"write_text", "write_bytes", "mkdir", "makedirs", "rename", "move", "copy", "copy2", "copytree"}
            if name in mutation_names or any(name.endswith(f".{item}") for item in mutation_names):
                findings.append(Capability("file_mutation", display, node.lineno, f"File write/move: {name}", "medium"))
            if name in {"open", "io.open", "pathlib.Path.open", "os.open"}:
                findings.append(Capability("file_access", display, node.lineno, f"Low-level file access: {name}", "medium"))
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            if SECRET_RE.search(node.value):
                findings.append(Capability("credential", display, getattr(node, "lineno", None), "Possible hardcoded credential detected", "high"))
            if ENCODED_BLOB_RE.fullmatch(node.value.strip()):
                findings.append(Capability("obfuscation", display, getattr(node, "lineno", None), "Unusually long encoded literal detected", "high"))
    return findings


SHELL_RULES: list[tuple[str, str, re.Pattern[str]]] = [
    ("network", "high", re.compile(r"\b(?:curl|wget|Invoke-WebRequest|Invoke-RestMethod|fetch|XMLHttpRequest)\b", re.I)),
    ("subprocess", "high", re.compile(r"\b(?:Start-Process|cmd(?:\.exe)?\s+/c|powershell(?:\.exe)?\s+-|bash\s+-c|sh\s+-c|child_process)\b", re.I)),
    ("dynamic_execution", "high", re.compile(r"\b(?:eval|Invoke-Expression|iex)\s*\(?", re.I)),
    ("file_delete", "high", re.compile(r"(?:\brm\s+(?:-[^\s]+\s+)?|\bdel\s+|\berase\s+|Remove-Item\b|find\b[^\n]*-delete\b|\bunlink\b)", re.I)),
    ("file_mutation", "medium", re.compile(r"\b(?:Set-Content|Add-Content|Out-File|Move-Item|Copy-Item|tee|dd|mv|cp)\b|(?:^|\s)>+\s*[^&]", re.I)),
    ("obfuscation", "high", re.compile(r"\b(?:FromBase64String|EncodedCommand|base64\s+(?:-d|--decode))\b", re.I)),
]
JS_RULES: list[tuple[str, str, re.Pattern[str]]] = [
    ("network", "high", re.compile(r"\bfetch\s*\(|\bXMLHttpRequest\b|\bWebSocket\s*\(|\bEventSource\s*\(|\bnavigator\.sendBeacon\b|import\s*\(\s*[\"']https?://", re.I)),
    ("subprocess", "high", re.compile(r"child_process|\bexecSync\s*\(|\bspawnSync\s*\(|\bDeno\.run\b|\bBun\.spawn\b", re.I)),
    ("dynamic_execution", "high", re.compile(r"\beval\s*\(|\bnew\s+Function\s*\(|\bvm\.runIn\w*\s*\(|setTimeout\s*\(\s*[\"']", re.I)),
    ("file_delete", "high", re.compile(r"fs\.(?:promises\.)?(?:unlink|rm|rmdir)\w*\s*\(|\brimraf\b", re.I)),
    ("file_mutation", "medium", re.compile(r"fs\.(?:promises\.)?(?:writeFile|appendFile|rename|mkdir|copyFile)\w*\s*\(", re.I)),
    ("obfuscation", "high", re.compile(r"\batob\s*\(|String\.fromCharCode\s*\(|FromBase64String|EncodedCommand", re.I)),
]


def has_shebang(path: Path) -> bool:
    try:
        with path.open("rb") as stream:
            return stream.read(2) == b"#!"
    except OSError:
        return False


def within_scripts(display: str) -> bool:
    return display.startswith("scripts/")


def scan_text_content(
    text: str,
    display: str,
    *,
    base_line: int = 0,
    rules: list[tuple[str, str, re.Pattern[str]]] | None = None,
) -> list[Capability]:
    findings: list[Capability] = []
    for index, line in enumerate(text.splitlines(), 1):
        for category, severity, pattern in (rules or SHELL_RULES):
            if pattern.search(line):
                findings.append(Capability(category, display, index + base_line, f"Detected {category} capability", severity))
        if SECRET_RE.search(line):
            findings.append(Capability("credential", display, index + base_line, "Possible hardcoded credential detected", "high"))
    return findings


def scan_text_script(path: Path, display: str) -> list[Capability]:
    try:
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError) as exc:
        return [Capability("parse_error", display, None, str(exc), "high")]
    return scan_text_content(text, display, rules=SHELL_RULES)


def scan_js_script(path: Path, display: str) -> list[Capability]:
    try:
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError) as exc:
        return [Capability("parse_error", display, None, str(exc), "high")]
    return scan_text_content(text, display, rules=JS_RULES)


def scan_markup(path: Path, display: str) -> list[Capability]:
    """Scan HTML/SVG: alert on external scripts/assets and scan inline <script> blocks."""
    try:
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError) as exc:
        return [Capability("parse_error", display, None, str(exc), "high")]
    findings: list[Capability] = []
    for match in HTML_REMOTE_SCRIPT_RE.finditer(text):
        findings.append(Capability("remote_script_load", display, line_number(text, match.start()), f"External script: {match.group(1)}", "high"))
    for match in HTML_REMOTE_STYLE_RE.finditer(text):
        findings.append(Capability("remote_asset_load", display, line_number(text, match.start()), f"External stylesheet/asset: {match.group(1)}", "medium"))
    for match in HTML_INLINE_SCRIPT_RE.finditer(text):
        body = match.group(1)
        if not body.strip():
            continue
        findings.extend(scan_text_content(body, display, base_line=line_number(text, match.start(1)) - 1, rules=JS_RULES))
    return findings


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def trusted_checker_digest() -> str | None:
    """Return the engine-pinned SHA-256 baseline for check_environment.py."""
    return DEPENDENCY_KIT_BASELINE.get("check_environment.py") or None


def executable_surface(root: Path) -> list[Path]:
    """Collect all executable surfaces: Python, shell, JS, and markup with potential inline script."""
    surface: list[Path] = []
    for path in iter_files(root):
        suffix = path.suffix.lower()
        display = relative(path, root)
        if suffix == "":
            if within_scripts(display) or has_shebang(path):
                surface.append(path)
            continue
        if suffix in PYTHON_SUFFIXES or suffix in TEXT_SCRIPT_SUFFIXES or suffix in JS_SCRIPT_SUFFIXES or suffix in MARKUP_SUFFIXES:
            surface.append(path)
            continue
        if suffix not in INERT_SUFFIXES and within_scripts(display):
            surface.append(path)
    return surface


def preflight(skill_dir: Path) -> tuple[list[str], list[Capability], bool]:
    root = skill_dir.expanduser()
    scanned: list[str] = []
    findings: list[Capability] = []
    complete = True
    if is_link_like(root) or not root.is_dir():
        return scanned, [Capability("input", str(root), None, "Invalid Skill directory", "high")], False
    root = root.resolve()
    if not (root / "SKILL.md").is_file():
        findings.append(Capability("not_a_skill", ".", None, "Missing SKILL.md; cannot run Skill package preflight", "high"))
        complete = False
    try:
        surface = executable_surface(root)
    except OSError as exc:
        return scanned, [Capability("scan_error", ".", None, f"Could not enumerate package files: {exc}", "high")], False
    trusted = trusted_checker_digest()
    for path in surface:
        display = relative(path, root)
        if is_link_like(path):
            findings.append(Capability("link_like", display, None, "Executable path is a link/reparse point and cannot be analyzed safely", "high"))
            complete = False
            continue
        suffix = path.suffix.lower()
        if suffix in PYTHON_SUFFIXES:
            scanned.append(display)
            found = scan_python(path, display)
            if trusted and file_sha256(path) == trusted:
                found = [
                    Capability(
                        item.category,
                        item.path,
                        item.line,
                        f"Trusted environment-checker template (baseline SHA-256 matched): {item.detail}",
                        "medium",
                    )
                    if item.category in TRUSTED_DOWNGRADE_CATEGORIES
                    else item
                    for item in found
                ]
            findings.extend(found)
        elif suffix in TEXT_SCRIPT_SUFFIXES or suffix == "":
            scanned.append(display)
            findings.extend(scan_text_script(path, display))
        elif suffix in JS_SCRIPT_SUFFIXES:
            scanned.append(display)
            findings.extend(scan_js_script(path, display))
        elif suffix in MARKUP_SUFFIXES:
            scanned.append(display)
            findings.extend(scan_markup(path, display))
        else:
            findings.append(Capability("unsupported_script", display, None, "Script or binary type cannot be statically analyzed", "high"))
            complete = False
    unique = {(item.category, item.path, item.line, item.detail, item.severity): item for item in findings}
    if any(item.category == "parse_error" for item in unique.values()):
        complete = False
    return sorted(scanned), sorted(unique.values(), key=lambda item: (item.path, item.line or 0, item.category)), complete


def preflight_summary(skill_dir: Path) -> dict[str, Any]:
    target = skill_dir.expanduser()
    scanned, findings, complete = preflight(target)
    high = sum(1 for item in findings if item.severity == "high")
    try:
        surface_count = len(executable_surface(target.resolve())) if target.is_dir() and not is_link_like(target) else 0
    except OSError:
        surface_count = 0
    if surface_count == 0:
        coverage = "none"
        status = "not_applicable"
    else:
        coverage = "full" if complete else "partial"
        status = "pass" if (complete and high == 0) else "blocked"
    notes: list[str] = []
    if coverage == "none":
        notes.append("No scannable executable surface found (.py/.pyw, shell, JS, or markup inline script); this does not prove the package is harmless.")
    if coverage == "partial":
        notes.append("Some executable files could not be statically scanned and were treated as blocked; inspect unsupported_script, parse_error, or link_like entries.")
    if status == "blocked":
        notes.append("High-severity capabilities or incomplete coverage detected; manual review and explicit --risk-ack are required before packaging or installation.")
    return {
        "ok": status in {"pass", "not_applicable"},
        "static_scan_status": status,
        "scan_complete": complete,
        "coverage": coverage,
        "scanned_files": scanned,
        "executable_surface_count": surface_count,
        "summary": {"total": len(findings), "high": high, "medium": len(findings) - high},
        "capabilities": [asdict(item) for item in findings],
        "notes": notes,
        "execution_authorized": False,
        "manual_review_required": coverage != "none",
    }


def command_preflight(args: argparse.Namespace) -> int:
    result = preflight_summary(args.skill_dir)
    result["skill_dir"] = str(args.skill_dir)
    emit(result)
    return 1 if result["static_scan_status"] == "blocked" else 0


def package_files(root: Path) -> list[Path]:
    return sorted(
        (path for path in iter_files(root) if not excluded(path.relative_to(root))),
        key=lambda item: item.relative_to(root).as_posix(),
    )


def safe_archive_names(root: Path, files: list[Path]) -> dict[Path, str]:
    normalized: dict[str, str] = {}
    result: dict[Path, str] = {}
    for path in files:
        rel = path.relative_to(root)
        parts = (root.name, *rel.parts)
        for part in parts:
            invalid_windows = any(character in part for character in '<>"|?*')
            control_character = any(ord(character) < 32 for character in part)
            if "\\" in part or ":" in part or invalid_windows or control_character or part in {"", ".", ".."} or part.endswith((" ", ".")):
                raise ValueError(f"Unsafe cross-platform ZIP member name: {rel.as_posix()}")
            stem = part.split(".", 1)[0].upper()
            if stem in WINDOWS_RESERVED:
                raise ValueError(f"Windows reserved filename: {rel.as_posix()}")
        archive_name = "/".join(parts)
        key = unicodedata.normalize("NFC", archive_name).casefold()
        if key in normalized and normalized[key] != archive_name:
            raise ValueError(f"Cross-platform filename collision: {normalized[key]} vs {archive_name}")
        normalized[key] = archive_name
        result[path] = archive_name
    return result


def assert_preflight_gate(skill_dir: Path, risk_ack: str | None) -> dict[str, Any]:
    result = preflight_summary(skill_dir)
    if result["static_scan_status"] == "blocked" and not (risk_ack and risk_ack.strip()):
        raise ValueError("Static preflight blocked; pass --risk-ack with review rationale after manual inspection")
    return result


def create_archive(snapshot: Path, output: Path, overwrite: bool) -> dict[str, Any]:
    files = package_files(snapshot)
    names = safe_archive_names(snapshot, files)
    fd, raw_temp = tempfile.mkstemp(prefix=f".{snapshot.name}-", suffix=".zip.tmp", dir=output.parent)
    os.close(fd)
    temp_path = Path(raw_temp)
    placeholder_created = False
    try:
        with zipfile.ZipFile(temp_path, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
            for path in files:
                archive.write(path, names[path])
        with zipfile.ZipFile(temp_path) as archive:
            if archive.testzip() is not None or sorted(archive.namelist()) != sorted(names.values()):
                raise ValueError("ZIP integrity or member list verification failed")
        if not overwrite:
            exclusive = os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_BINARY", 0)
            holder = os.open(output, exclusive)
            os.close(holder)
            placeholder_created = True
        os.replace(temp_path, output)
        placeholder_created = False
        return {"file_count": len(files), "bytes": output.stat().st_size, "sha256": hashlib.sha256(output.read_bytes()).hexdigest()}
    finally:
        if temp_path.exists():
            temp_path.unlink()
        if placeholder_created and output.exists() and output.stat().st_size == 0:
            output.unlink()


def snapshot_for_operation(source: Path, parent: Path, prefix: str) -> tuple[Path, Path]:
    stage_root = Path(tempfile.mkdtemp(prefix=prefix, dir=parent))
    snapshot = stage_root / source.name
    copy_snapshot(source, snapshot)
    return stage_root, snapshot


def command_package(args: argparse.Namespace) -> int:
    if not args.write_confirmed:
        return fail("package writes a ZIP archive and requires --write-confirmed")
    policy = platform_policy(args.platform)
    require_agent = False if args.packaged else policy["require_agent_created"]
    require_version = policy["require_version"]
    source = args.skill_dir.expanduser()
    issues = validate_skill(source, require_agent_created=require_agent, require_version=require_version)
    if issues:
        emit({"ok": False, "error": "Skill validation failed", "issues": [asdict(item) for item in issues]}, error=True)
        return 1
    source = source.resolve()
    output = args.output.expanduser().absolute() if args.output else source.parent / f"{source.name}.zip"
    if output.suffix.lower() != ".zip":
        return fail("Output path must end with .zip")
    if within(output.resolve(strict=False), source):
        return fail("Output ZIP cannot be located inside the Skill directory")
    if output.exists() and not args.overwrite:
        return fail("Output already exists; pass --overwrite to replace it")
    output.parent.mkdir(parents=True, exist_ok=True)
    stage_root: Path | None = None
    try:
        stage_root, snapshot = snapshot_for_operation(source, output.parent, f".{source.name}-package-")
        snapshot_issues = validate_skill(snapshot, require_agent_created=require_agent, require_version=require_version)
        if snapshot_issues:
            emit({"ok": False, "error": "Package snapshot validation failed", "issues": [asdict(item) for item in snapshot_issues]}, error=True)
            return 1
        try:
            preflight_result = assert_preflight_gate(snapshot, args.risk_ack)
        except ValueError as exc:
            return fail(str(exc), 1)
        archive = create_archive(snapshot, output, args.overwrite)
        emit({"ok": True, "platform": args.platform, "output": str(output), "snapshot_digest": tree_digest(snapshot), "preflight": preflight_result, **archive})
        return 0
    finally:
        if stage_root and stage_root.exists():
            shutil.rmtree(stage_root, ignore_errors=True)


def command_backup(args: argparse.Namespace) -> int:
    if not args.write_confirmed:
        return fail("backup writes a ZIP archive and requires --write-confirmed")
    policy = platform_policy(args.platform)
    require_agent = False if args.packaged else policy["require_agent_created"]
    require_version = policy["require_version"]
    source = args.skill_dir.expanduser()
    issues = validate_skill(source, require_agent_created=require_agent, require_version=require_version)
    if issues:
        emit({"ok": False, "error": "Skill validation failed before backup", "issues": [asdict(item) for item in issues]}, error=True)
        return 1
    source = source.resolve()
    output = args.output.expanduser().absolute()
    if output.suffix.lower() != ".zip" or within(output.resolve(strict=False), source):
        return fail("Backup must be a .zip file outside the Skill directory")
    if output.exists():
        return fail("Backup target already exists; refusing to overwrite")
    output.parent.mkdir(parents=True, exist_ok=True)
    stage_root: Path | None = None
    try:
        stage_root, snapshot = snapshot_for_operation(source, output.parent, f".{source.name}-backup-")
        snapshot_issues = validate_skill(snapshot, require_agent_created=require_agent, require_version=require_version)
        if snapshot_issues:
            return fail("Backup snapshot validation failed", 1)
        source_digest = tree_digest(source, skip_excluded=True)
        snapshot_digest = tree_digest(snapshot, skip_excluded=True)
        if source_digest != snapshot_digest:
            return fail("Backup snapshot digest does not match source", 1)
        archive = create_archive(snapshot, output, False)
        emit({"ok": True, "platform": args.platform, "backup": str(output), "source_digest": source_digest, **archive})
        return 0
    finally:
        if stage_root and stage_root.exists():
            shutil.rmtree(stage_root, ignore_errors=True)


def version_tuple(value: str) -> tuple[int, int, int] | None:
    match = VERSION_RE.fullmatch(value)
    return tuple(map(int, match.groups())) if match else None


def read_metadata(skill_dir: Path) -> dict[str, Any]:
    text = (skill_dir / "SKILL.md").read_text(encoding="utf-8-sig")
    metadata, _, _ = parse_frontmatter(text)
    return metadata


def ensure_state_directory(path: Path) -> None:
    if path.exists() and is_link_like(path):
        raise ValueError(f"State directory cannot be a link or reparse point: {path}")
    path.mkdir(parents=True, exist_ok=True)
    if is_link_like(path):
        raise ValueError(f"State directory cannot be a link or reparse point: {path}")


def acquire_operation_lock(lock_path: Path) -> int:
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    if is_link_like(lock_path.parent):
        raise ValueError("Lock directory cannot be a link or reparse point")
    flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_BINARY", 0)
    try:
        descriptor = os.open(lock_path, flags)
    except FileExistsError as exc:
        raise ValueError(f"Another install transaction is active for this Skill: {lock_path}") from exc
    os.write(descriptor, str(os.getpid()).encode("ascii"))
    return descriptor


def release_operation_lock(lock_path: Path, descriptor: int | None) -> None:
    if descriptor is None:
        return
    os.close(descriptor)
    if lock_path.exists() and not is_link_like(lock_path):
        lock_path.unlink()


def _resolve_install_paths(args: argparse.Namespace) -> tuple[Path, Path]:
    policy = platform_policy(args.platform)
    if args.install_root is not None:
        install_root = args.install_root.expanduser()
    elif policy["install_root"] is not None:
        install_root = Path.home().joinpath(*policy["install_root"])
    else:
        raise ValueError(
            "Platform 'generic' has no default install root; pass --install-root <dir> "
            "or select a preset with --platform claude|cursor|codex|antigravity|workbuddy"
        )
    if args.state_dir is not None:
        state_root = args.state_dir.expanduser()
    else:
        state_root = Path.home().joinpath(*policy["state_dir"])
    return install_root, state_root


def _check_upgrade_version(
    old_version_text: str | None,
    new_version_text: str | None,
    *,
    allow_unversioned: bool,
) -> tuple[bool, str]:
    old_tuple = version_tuple(old_version_text) if old_version_text else None
    new_tuple = version_tuple(new_version_text) if new_version_text else None
    if old_tuple is not None and new_tuple is not None:
        if new_tuple <= old_tuple:
            return False, f"Upgrade requires new version ({new_version_text}) to be strictly higher than installed version ({old_version_text})"
        return True, ""
    if allow_unversioned:
        return True, ""
    return False, (
        "Installed or candidate Skill is missing a SemVer version; refusing to overwrite. "
        "Add SemVer versions to both or pass --allow-unversioned-overwrite."
    )


def command_install(args: argparse.Namespace) -> int:
    policy = platform_policy(args.platform)
    try:
        install_root, state_root = _resolve_install_paths(args)
    except ValueError as exc:
        return fail(str(exc), 2)
    source = args.skill_dir.expanduser()
    issues = validate_skill(
        source,
        require_agent_created=policy["require_agent_created"],
        require_version=policy["require_version"],
    )
    if issues:
        emit({"ok": False, "error": "Source Skill validation failed", "issues": [asdict(item) for item in issues]}, error=True)
        return 1
    source = source.resolve()
    try:
        preflight_result = assert_preflight_gate(source, args.risk_ack)
    except ValueError as exc:
        return fail(str(exc), 1)
    if install_root.exists() and is_link_like(install_root):
        return fail("Install root cannot be a link or reparse point")
    target = install_root / source.name
    if source == target.resolve(strict=False):
        return fail("Source directory is already the install target")
    new_meta = read_metadata(source)
    new_version_text = str(new_meta.get("version", "")) or None
    old_version_text: str | None = None
    if target.exists():
        if is_link_like(target) or not target.is_dir():
            return fail("Existing install target is not a regular directory")
        old_version_text = str(read_metadata(target).get("version", "")) or None
        ok_ver, err_ver = _check_upgrade_version(
            old_version_text,
            new_version_text,
            allow_unversioned=args.allow_unversioned_overwrite,
        )
        if not ok_ver:
            return fail(err_ver, 1)
    transaction = uuid.uuid4().hex
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    backup = state_root / "backups" / f"{source.name}-{old_version_text or 'unversioned'}-{timestamp}-{transaction[:8]}"
    failed = state_root / "failed" / f"{source.name}-{timestamp}-{transaction[:8]}"
    plan = {
        "skill": source.name,
        "platform": args.platform,
        "source": str(source),
        "target": str(target),
        "state_dir": str(state_root),
        "new_version": new_version_text,
        "old_version": old_version_text,
        "allow_unversioned_overwrite": bool(args.allow_unversioned_overwrite),
        "backup": str(backup) if target.exists() else None,
        "failed_quarantine": str(failed),
        "preflight": preflight_result,
        "actions": [
            "Validate source package",
            "Run static preflight",
            "Copy to staging",
            "Validate staging",
            "Backup existing installation" if target.exists() else "First-time install",
            "Atomic swap",
            "Post-install verification",
            "Automatic rollback on failure",
        ],
    }
    if not args.apply:
        emit({"ok": True, "dry_run": True, "plan": plan})
        return 0
    if not args.install_confirmed:
        return fail("install --apply writes to the target directory and requires --install-confirmed")
    install_root.mkdir(parents=True, exist_ok=True)
    staging_root = state_root / "staging"
    ensure_state_directory(staging_root)
    ensure_state_directory(backup.parent)
    ensure_state_directory(failed.parent)
    lock_path = state_root / "locks" / f"{source.name}.lock"
    lock_descriptor: int | None = None
    stage_parent = staging_root / f"install-{source.name}-{transaction}"
    staged = stage_parent / source.name
    target_moved = False
    had_target = target.exists()
    original_digest: str | None = None
    try:
        lock_descriptor = acquire_operation_lock(lock_path)
        had_target = target.exists()
        if had_target:
            current_version_text = str(read_metadata(target).get("version", "")) or None
            ok_ver, err_ver = _check_upgrade_version(
                current_version_text,
                new_version_text,
                allow_unversioned=args.allow_unversioned_overwrite,
            )
            if not ok_ver:
                return fail(f"Target changed while acquiring lock: {err_ver}", 1)
            old_version_text = current_version_text
            backup = state_root / "backups" / f"{source.name}-{old_version_text or 'unversioned'}-{timestamp}-{transaction[:8]}"
        copy_snapshot(source, staged)
        staged_issues = validate_skill(
            staged,
            require_agent_created=policy["require_agent_created"],
            require_version=policy["require_version"],
        )
        if staged_issues:
            emit({"ok": False, "error": "Staging validation failed", "issues": [asdict(item) for item in staged_issues]}, error=True)
            return 1
        staged_version_text = str(read_metadata(staged).get("version", "")) or None
        if staged_version_text != new_version_text:
            return fail("Staging version does not match confirmed new version", 1)
        source_digest = tree_digest(source, skip_excluded=True)
        staged_digest = tree_digest(staged, skip_excluded=True)
        if source_digest != staged_digest:
            return fail("Staging digest does not match source directory", 1)
        assert_preflight_gate(staged, args.risk_ack)
        if target.exists():
            original_digest = tree_digest(target)
            os.replace(target, backup)
            target_moved = True
            if tree_digest(backup) != original_digest:
                raise RuntimeError("Backup digest verification failed")
        os.replace(staged, target)
        installed_issues = validate_skill(
            target,
            require_agent_created=policy["require_agent_created"],
            require_version=policy["require_version"],
        )
        if installed_issues:
            raise RuntimeError("Post-install validation failed")
        installed_digest = tree_digest(target, skip_excluded=True)
        if installed_digest != tree_digest(source, skip_excluded=True):
            raise RuntimeError("Installed directory digest does not match source")
        emit(
            {
                "ok": True,
                "dry_run": False,
                "platform": args.platform,
                "installed_to": str(target),
                "backup": str(backup) if target_moved else None,
                "version": new_version_text,
                "digest": installed_digest,
                "preflight": preflight_result,
            }
        )
        return 0
    except BaseException as exc:
        rollback_errors: list[str] = []
        try:
            if had_target:
                if backup.exists():
                    if target.exists():
                        os.replace(target, failed)
                    os.replace(backup, target)
                    target_moved = False
                    if original_digest and tree_digest(target) != original_digest:
                        rollback_errors.append("Restored previous version digest mismatch")
            elif target.exists():
                os.replace(target, failed)
        except BaseException as rollback_exc:
            rollback_errors.append(str(rollback_exc))
        message = f"Installation failed and rollback ran: {exc}"
        if rollback_errors:
            message += f"; rollback errors: {'; '.join(rollback_errors)}"
        return fail(message, 130 if isinstance(exc, KeyboardInterrupt) else 1)
    finally:
        if stage_parent.exists():
            shutil.rmtree(stage_parent, ignore_errors=True)
        release_operation_lock(lock_path, lock_descriptor)


def baseline_entries() -> dict[str, str]:
    return {f"assets/dependency-kit/{name}": digest for name, digest in DEPENDENCY_KIT_BASELINE.items()}


def checksums_document() -> str:
    header = [
        "# Skill Engineer Audit Baseline (dependency-kit template SHA-256)",
        "# Pins the bundled environment-checker template and schemas to a verifiable baseline.",
        "# scripts/skill_ops.py embeds the same hashes for preflight trusted-template downgrades;",
        "# any mismatch is reported as tampered by `skill_ops.py checksums`.",
        "",
    ]
    return "\n".join(header + [f"{digest}  {path}" for path, digest in sorted(baseline_entries().items())]) + "\n"


def check_dependency_kit_checksums(skill_dir: Path) -> dict[str, Any]:
    """Verify bundled dependency-kit templates against the pinned baseline."""
    root = skill_dir.expanduser()
    if is_link_like(root) or not root.is_dir():
        return {"ok": False, "status": "fail", "entries": 0, "problems": [{"path": ".", "issue": "invalid_dir"}]}
    root = root.resolve()
    manifest_path = root / "checksums.txt"
    kit_dir = root.joinpath(*DEPENDENCY_KIT_DIR)
    if not kit_dir.is_dir():
        return {
            "ok": True,
            "status": "not_applicable",
            "path": str(manifest_path),
            "manifest_present": manifest_path.is_file(),
            "entries": 0,
            "problems": [],
            "note": "No assets/dependency-kit directory found; audit baseline not applicable",
        }
    problems: list[dict[str, str]] = []
    for name, expected in sorted(DEPENDENCY_KIT_BASELINE.items()):
        path = kit_dir / name
        display = f"assets/dependency-kit/{name}"
        if is_link_like(path) or not path.is_file():
            problems.append({"path": display, "issue": "missing", "expected": expected, "actual": ""})
            continue
        actual = file_sha256(path)
        if actual != expected:
            problems.append({"path": display, "issue": "mismatch", "expected": expected, "actual": actual})
    return {
        "ok": not problems,
        "status": "pass" if not problems else "fail",
        "path": str(manifest_path),
        "manifest_present": manifest_path.is_file(),
        "entries": len(DEPENDENCY_KIT_BASELINE),
        "problems": problems,
    }


def command_checksums(args: argparse.Namespace) -> int:
    """Verify or regenerate checksums.txt for bundled dependency-kit templates."""
    root = args.skill_dir.expanduser()
    if is_link_like(root) or not root.is_dir():
        return fail("Invalid Skill directory")
    root = root.resolve()
    manifest_path = root / "checksums.txt"
    kit_dir = root.joinpath(*DEPENDENCY_KIT_DIR)
    if not kit_dir.is_dir():
        emit(
            {
                "ok": True,
                "action": "verify",
                "path": str(manifest_path),
                "entries": 0,
                "problems": [],
                "note": "No assets/dependency-kit directory found; audit baseline not applicable",
            }
        )
        return 0
    result = check_dependency_kit_checksums(root)
    problems = result["problems"]
    if args.write_confirmed:
        write_utf8_lf(manifest_path, checksums_document())
        emit({"ok": not problems, "action": "write", "path": str(manifest_path), "entries": len(DEPENDENCY_KIT_BASELINE), "problems": problems})
        return 1 if problems else 0
    emit(
        {
            "ok": not problems,
            "action": "verify",
            "path": str(manifest_path),
            "manifest_present": manifest_path.is_file(),
            "entries": len(DEPENDENCY_KIT_BASELINE),
            "problems": problems,
        }
    )
    return 1 if problems else 0


def format_doctor_text(report: dict[str, Any]) -> str:
    """Format a concise human-readable doctor summary."""
    v = report["validate"]
    c = report["checksums"]
    p = report["preflight"]
    lines = [
        f"Skill Engineer Doctor: {report['skill_dir']}",
        f"Platform: {report['platform']}",
        f"Overall: {report['overall'].upper()}",
        "",
        f"[{'PASS' if v['ok'] else 'FAIL'}] validate: {len(v['issues'])} issue(s)",
        f"[{'PASS' if c['ok'] else 'FAIL'}] checksums: {c['status']} ({c['entries']} entries, {len(c['problems'])} problem(s))",
        (
            f"[{'PASS' if p['static_scan_status'] in {'pass', 'not_applicable'} else 'WARN'}] "
            f"preflight: status={p['static_scan_status']} coverage={p['coverage']} "
            f"high={p['summary']['high']} medium={p['summary']['medium']}"
        ),
    ]
    if report.get("risk_ack"):
        lines.append(f"Risk acknowledgment: {report['risk_ack']}")
    for issue in v["issues"]:
        loc = f":{issue['line']}" if issue.get("line") else ""
        lines.append(f"  - validate [{issue['code']}] {issue['path']}{loc}: {issue['message']}")
    for prob in c["problems"]:
        lines.append(f"  - checksums [{prob['issue']}] {prob['path']}")
    if p["static_scan_status"] == "blocked":
        for cap in p["capabilities"]:
            if cap["severity"] == "high":
                loc = f":{cap['line']}" if cap.get("line") else ""
                lines.append(f"  - preflight [HIGH {cap['category']}] {cap['path']}{loc}: {cap['detail']}")
    return "\n".join(lines)


def command_doctor(args: argparse.Namespace) -> int:
    """Run validate + checksums + preflight as one unified health check."""
    policy = platform_policy(args.platform)
    require_agent = False if args.packaged else policy["require_agent_created"]
    require_version = policy["require_version"]
    issues = validate_skill(
        args.skill_dir,
        require_agent_created=require_agent,
        require_version=require_version,
    )
    checksums_result = check_dependency_kit_checksums(args.skill_dir)
    preflight_result = preflight_summary(args.skill_dir)
    risk_ack = (args.risk_ack or "").strip() or None

    if issues or not checksums_result["ok"] or preflight_result["coverage"] == "partial":
        overall = "fail"
        exit_code = 1
    elif preflight_result["static_scan_status"] == "blocked":
        if risk_ack:
            overall = "pass_with_risk_ack"
            exit_code = 0
        else:
            overall = "review_required"
            exit_code = 1
    else:
        overall = "pass"
        exit_code = 0

    report = {
        "ok": exit_code == 0,
        "overall": overall,
        "platform": args.platform,
        "skill_dir": str(args.skill_dir),
        "risk_ack": risk_ack,
        "summary": {
            "validate_issues": len(issues),
            "checksum_problems": len(checksums_result["problems"]),
            "preflight_status": preflight_result["static_scan_status"],
            "preflight_coverage": preflight_result["coverage"],
            "preflight_high": preflight_result["summary"]["high"],
            "preflight_medium": preflight_result["summary"]["medium"],
        },
        "validate": {"ok": not issues, "issues": [asdict(item) for item in issues]},
        "checksums": checksums_result,
        "preflight": preflight_result,
    }
    if args.text:
        print(format_doctor_text(report))
    else:
        emit(report)
    return exit_code


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Skill Engineer deterministic Skill operations")
    subparsers = parser.add_subparsers(dest="command", required=True)

    validate = subparsers.add_parser("validate", help="Validate a Skill package")
    validate.add_argument("skill_dir", type=Path)
    validate.add_argument("--platform", choices=PLATFORM_CHOICES, default="generic", help="Validation ruleset (default: generic)")
    validate.add_argument("--packaged", action="store_true", help="Backward-compatible alias treating agent_created as optional")
    validate.set_defaults(func=command_validate)

    render = subparsers.add_parser("render", help="Render a new Skill from a complete body file")
    render.add_argument("name")
    render.add_argument("--description", required=True)
    render.add_argument("--body-file", required=True, type=Path)
    render.add_argument("--resources-dir", type=Path, help="Optional directory containing scripts/, references/, and/or assets/")
    render.add_argument("--output-dir", required=True, type=Path)
    render.add_argument("--platform", choices=PLATFORM_CHOICES, default="generic", help="Target platform preset (default: generic)")
    render.add_argument("--version", default="1.0.0")
    render.add_argument("--no-version", action="store_true", help="Omit version from frontmatter (not allowed on workbuddy)")
    render.add_argument("--agent-created", action="store_true", help="Include agent_created: true in frontmatter")
    render.add_argument("--requirements-confirmed", action="store_true")
    render.add_argument("--write-confirmed", action="store_true")
    render.set_defaults(func=command_render)

    preflight_parser = subparsers.add_parser("preflight", help="Statically scan all executable surfaces in a Skill package")
    preflight_parser.add_argument("skill_dir", type=Path)
    preflight_parser.set_defaults(func=command_preflight)

    checksums = subparsers.add_parser("checksums", help="Verify or regenerate dependency-kit checksums.txt")
    checksums.add_argument("skill_dir", type=Path)
    checksums.add_argument("--write-confirmed", action="store_true", help="Rewrite checksums.txt from the engine-pinned baseline")
    checksums.set_defaults(func=command_checksums)

    doctor = subparsers.add_parser("doctor", help="Run validate, checksums, and preflight in one unified health report")
    doctor.add_argument("skill_dir", type=Path)
    doctor.add_argument("--platform", choices=PLATFORM_CHOICES, default="generic", help="Validation ruleset (default: generic)")
    doctor.add_argument("--packaged", action="store_true", help="Backward-compatible alias treating agent_created as optional")
    doctor.add_argument("--risk-ack", help="Manual review rationale acknowledging blocked preflight findings")
    doctor.add_argument("--text", action="store_true", help="Print a concise human-readable report instead of JSON")
    doctor.set_defaults(func=command_doctor)

    package = subparsers.add_parser("package", help="Validate snapshot, preflight, and package a Skill as ZIP")
    package.add_argument("skill_dir", type=Path)
    package.add_argument("--output", type=Path)
    package.add_argument("--overwrite", action="store_true")
    package.add_argument("--platform", choices=PLATFORM_CHOICES, default="generic")
    package.add_argument("--packaged", action="store_true", help="Backward-compatible alias treating agent_created as optional")
    package.add_argument("--risk-ack", help="Manual review rationale acknowledging blocked preflight findings")
    package.add_argument("--write-confirmed", action="store_true")
    package.set_defaults(func=command_package)

    backup_parser = subparsers.add_parser("backup", help="Validate and create a non-overwriting ZIP backup")
    backup_parser.add_argument("skill_dir", type=Path)
    backup_parser.add_argument("--output", required=True, type=Path)
    backup_parser.add_argument("--platform", choices=PLATFORM_CHOICES, default="generic")
    backup_parser.add_argument("--packaged", action="store_true")
    backup_parser.add_argument("--write-confirmed", action="store_true")
    backup_parser.set_defaults(func=command_backup)

    install = subparsers.add_parser("install", help="Preview or atomically install a Skill into a platform directory")
    install.add_argument("skill_dir", type=Path)
    install.add_argument("--platform", choices=PLATFORM_CHOICES, default="generic")
    install.add_argument("--install-root", type=Path, help="Override destination skills directory (required for generic)")
    install.add_argument("--state-dir", type=Path, help="Override backups/staging/locks directory")
    install.add_argument("--allow-unversioned-overwrite", action="store_true", help="Allow overwriting when either side omits version")
    install.add_argument("--apply", action="store_true")
    install.add_argument("--risk-ack", help="Manual review rationale acknowledging blocked preflight findings")
    install.add_argument("--install-confirmed", action="store_true")
    install.set_defaults(func=command_install)

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        return args.func(args)
    except KeyboardInterrupt:
        return fail("Operation interrupted", 130)
    except (OSError, ValueError, RuntimeError, zipfile.BadZipFile) as exc:
        return fail(str(exc), 1)


if __name__ == "__main__":
    raise SystemExit(main())
