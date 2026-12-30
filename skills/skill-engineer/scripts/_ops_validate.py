"""Shared constants, frontmatter parsing, filesystem helpers, and Skill validation."""

from __future__ import annotations

import ast
import hashlib
import json
import os
import re
import shutil
import sys
from dataclasses import dataclass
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

TEXT_SUFFIXES = {
    ".md", ".txt", ".py", ".pyw", ".json", ".yaml", ".yml", ".toml",
    ".ini", ".cfg", ".csv", ".tsv", ".sh", ".ps1", ".bat", ".cmd",
    ".js", ".mjs", ".cjs", ".html", ".htm", ".xhtml", ".svg",
}
PYTHON_SUFFIXES = {".py", ".pyw"}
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

DESCRIPTION_MIN_CHARS = 20
DESCRIPTION_MAX_CHARS = 1024
DESCRIPTION_RECOMMENDED_MAX = 350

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
    """Parse AgentSkills YAML frontmatter (flat keys, >/| scalars, 1-level map or string list)."""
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
            issues.append(Issue("frontmatter_invalid", "SKILL.md", index + 1, "Unexpected indentation outside a block scalar, list, or mapping"))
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
            # Support 1-level YAML string lists (e.g., `paths:`) and 1-level mappings (e.g., `metadata:`).
            nested_map: dict[str, Any] = {}
            nested_list: list[Any] = []
            kind: str | None = None
            j = index + 1
            while j < end:
                nxt = lines[j]
                if not nxt.strip() or nxt.lstrip().startswith("#"):
                    j += 1
                    continue
                indent = len(nxt) - len(nxt.lstrip(" "))
                if indent == 0:
                    break
                item_text = nxt.strip()
                if item_text.startswith("- "):
                    if kind == "map":
                        issues.append(Issue("frontmatter_invalid", "SKILL.md", j + 1, f"Cannot mix list items and mappings under '{key}'"))
                        j += 1
                        continue
                    kind = "list"
                    try:
                        nested_list.append(parse_scalar(item_text[2:]))
                    except (ValueError, SyntaxError) as exc:
                        issues.append(Issue("frontmatter_value", "SKILL.md", j + 1, f"Cannot parse list item under '{key}': {exc}"))
                    j += 1
                    continue
                if kind == "list":
                    issues.append(Issue("frontmatter_invalid", "SKILL.md", j + 1, f"Cannot mix mappings and list items under '{key}'"))
                    j += 1
                    continue
                kind = "map"
                if ":" not in item_text:
                    issues.append(Issue("frontmatter_invalid", "SKILL.md", j + 1, f"Nested entry under '{key}' must use key: value syntax"))
                    j += 1
                    continue
                sub_key, sub_raw = item_text.split(":", 1)
                sub_key = sub_key.strip()
                if sub_key in nested_map:
                    issues.append(Issue("frontmatter_duplicate", "SKILL.md", j + 1, f"Duplicate nested key '{key}.{sub_key}'"))
                else:
                    try:
                        nested_map[sub_key] = parse_scalar(sub_raw)
                    except (ValueError, SyntaxError) as exc:
                        issues.append(Issue("frontmatter_value", "SKILL.md", j + 1, f"Cannot parse '{key}.{sub_key}': {exc}"))
                j += 1
            if kind == "list":
                metadata[key] = nested_list
            elif kind == "map":
                metadata[key] = nested_map
            else:
                metadata[key] = ""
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
    if not isinstance(description, str) or len(description.strip()) < DESCRIPTION_MIN_CHARS or len(description.strip()) > DESCRIPTION_MAX_CHARS:
        issues.append(Issue("description", "SKILL.md", None, f"description must be {DESCRIPTION_MIN_CHARS}-{DESCRIPTION_MAX_CHARS} chars"))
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


def collect_validate_warnings(skill_dir: Path) -> list[Issue]:
    """Return non-blocking advisory warnings (such as description budget guidance)."""
    root = skill_dir.expanduser()
    if is_link_like(root) or not root.is_dir():
        return []
    skill_file = root.resolve() / "SKILL.md"
    if not skill_file.is_file() or is_link_like(skill_file):
        return []
    try:
        skill_text = skill_file.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError):
        return []
    metadata, _, _ = parse_frontmatter(skill_text)
    description = metadata.get("description")
    warnings: list[Issue] = []
    if isinstance(description, str):
        length = len(description.strip())
        if length > DESCRIPTION_RECOMMENDED_MAX:
            warnings.append(
                Issue(
                    "description_budget",
                    "SKILL.md",
                    None,
                    (
                        f"description is {length} chars (recommended 120-320, warning above "
                        f"{DESCRIPTION_RECOMMENDED_MAX}); trim startup context cost while keeping hard limit <= {DESCRIPTION_MAX_CHARS}"
                    ),
                    severity="warning",
                )
            )
    return warnings
