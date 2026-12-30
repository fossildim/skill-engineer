"""Static security preflight scanning for Skill packages (Python 3.9+ stdlib only)."""

from __future__ import annotations

import ast
import hashlib
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from _ops_validate import (
    DEPENDENCY_KIT_BASELINE,
    PYTHON_SUFFIXES,
    SECRET_RE,
    is_link_like,
    iter_files,
    line_number,
    relative,
)

ENCODED_BLOB_RE = re.compile(r"^[A-Za-z0-9+/=_-]{160,}$")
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


@dataclass(frozen=True)
class Capability:
    category: str
    path: str
    line: int | None
    detail: str
    severity: str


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
