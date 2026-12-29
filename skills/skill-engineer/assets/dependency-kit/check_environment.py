#!/usr/bin/env python3
"""Read-only environment checker for dependency-aware AgentSkills packages."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

VERSION_RE = re.compile(
    r"(?<![0-9])(0|[1-9][0-9]{0,5})(?:\.(0|[1-9][0-9]{0,5}))?(?:\.(0|[1-9][0-9]{0,5}))?",
    re.ASCII,
)
VALID_TYPES = {
    "cli", "cli_probe", "env", "file", "json_field",
    "mcp", "mcp_probe", "auth_probe", "python", "url",
}
PROBE_REASON_CODES = {
    "ok",
    "auth_expired_or_invalid",
    "permission_denied",
    "quota_or_rate_limit",
    "service_error",
    "network_or_timeout",
    "version_incompatible",
    "configuration_invalid",
    "mcp_not_registered",
    "probe_failed",
}
EVIDENCE_LABELS = {"verified", "partial", "inferred", "unverified"}
SETUP_OUTPUT_FIELDS = {
    "official_home_url", "official_docs_url", "download_url", "login_url",
    "credential_url", "console_path", "scopes", "credential_storage", "steps",
    "verify", "rotate_or_revoke", "verified_at", "applies_to_version",
}

PLATFORM_MCP_CONFIGS: dict[str, tuple[tuple[str, ...], ...]] = {
    "generic": (),
    "claude": ((".claude.json",), (".claude", "mcp.json")),
    "cursor": ((".cursor", "mcp.json"),),
    "codex": ((".codex", "mcp.json"),),
    "antigravity": ((".gemini", "antigravity", "mcp_config.json"),),
    "workbuddy": ((".workbuddy", "mcp.json"),),
}
VALID_PLATFORMS = tuple(PLATFORM_MCP_CONFIGS.keys())

SKILL_ROOT = Path(__file__).resolve().parents[1]
PATH_SCOPE_MESSAGE = (
    "Check path is outside allowed scope (defaults to the Skill package root; "
    "grant external directories explicitly with --allow-path-root)"
)


def load_json(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError(f"JSON root must be an object: {path}")
    return data


def parse_version(value: str) -> tuple[int, int, int] | None:
    match = VERSION_RE.search(value)
    if not match:
        return None
    return tuple(int(item or 0) for item in match.groups())


def nested_field(data: Any, field: str) -> bool:
    current = data
    for part in field.split("."):
        if not isinstance(current, dict) or part not in current:
            return False
        current = current[part]
    return current not in (None, "", [], {})


def filtered_setup(setup: Any) -> dict[str, Any]:
    if not isinstance(setup, dict):
        return {}
    return {key: setup[key] for key in SETUP_OUTPUT_FIELDS if key in setup}


def allowed_check_roots(extra: list[Path] | None = None) -> tuple[Path, ...]:
    """Roots a manifest-declared path check may resolve into.

    The default scope is the Skill package itself. Out-of-package paths require the
    host or user to grant them explicitly so an untrusted manifest cannot turn this
    checker into a general path-existence oracle.
    """
    roots: list[Path] = [SKILL_ROOT]
    for chunk in os.environ.get("SKILL_CHECK_ROOTS", "").split(os.pathsep):
        if chunk.strip():
            roots.append(Path(chunk.strip()).expanduser())
    roots.extend(Path(item).expanduser() for item in extra or [])
    resolved: list[Path] = []
    for root in roots:
        try:
            resolved.append(root.resolve(strict=False))
        except OSError:
            continue
    return tuple(dict.fromkeys(resolved))


def mask_check_path(raw: str) -> str:
    """Mask a declared path so out-of-scope probing never echoes the real location."""
    trimmed = raw.rstrip("/\\")
    name = re.split(r"[/\\]", trimmed)[-1] or trimmed
    return f".../{name}"


def display_check_path(raw: str, resolved: Path) -> str:
    """Show in-package paths verbatim; mask anything outside the package."""
    if resolved == SKILL_ROOT or SKILL_ROOT in resolved.parents:
        return raw
    return mask_check_path(raw)


def scope_check_path(raw: str, allowed_roots: tuple[Path, ...]) -> tuple[Path | None, str]:
    """Resolve a declared path and confine it to the allowed roots."""
    if not raw.strip():
        return None, ""
    candidate = Path(os.path.expandvars(raw)).expanduser()
    if not candidate.is_absolute():
        candidate = SKILL_ROOT / candidate
    try:
        candidate = candidate.resolve(strict=False)
    except OSError:
        return None, mask_check_path(raw)
    for root in allowed_roots:
        if candidate == root or root in candidate.parents:
            return candidate, display_check_path(raw, candidate)
    return None, mask_check_path(raw)


def resolve_mcp_configs(platform: str, explicit_configs: list[Path] | None) -> tuple[Path, ...]:
    """Resolve candidate MCP configuration files from explicit flags or platform preset."""
    if explicit_configs:
        return tuple(Path(item).expanduser() for item in explicit_configs)
    home = Path.home()
    return tuple(home.joinpath(*parts) for parts in PLATFORM_MCP_CONFIGS.get(platform, ()))


def safe_cli_name(command: str) -> bool:
    return bool(
        command
        and Path(command).name == command
        and "/" not in command
        and "\\" not in command
        and re.fullmatch(r"[A-Za-z0-9._-]+", command)
    )


def validate_manifest(manifest: dict[str, Any]) -> None:
    top_allowed = {"schema_version", "capabilities", "dependencies", "functional_degradations"}
    dependency_allowed = {
        "id", "type", "required", "auth_type", "capabilities", "checks", "setup", "degradation",
    }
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
    if set(manifest) - top_allowed:
        raise ValueError(f"Unknown top-level fields: {sorted(set(manifest) - top_allowed)}")
    if manifest.get("schema_version") != "1":
        raise ValueError("schema_version must be the string '1'")
    capabilities = manifest.get("capabilities")
    if not isinstance(capabilities, list) or not capabilities or not all(isinstance(item, str) and item for item in capabilities):
        raise ValueError("capabilities must be a non-empty array of strings")
    declared_capabilities = set(capabilities)
    dependencies = manifest.get("dependencies")
    if not isinstance(dependencies, list):
        raise ValueError("dependencies must be an array")
    functional = manifest.get("functional_degradations")
    if not isinstance(functional, list) or not functional:
        raise ValueError("functional_degradations must be a non-empty array")
    covered: set[str] = set()
    required_degradation_fields = {
        "capability", "trigger", "fallback", "user_input",
        "limitations", "evidence_label", "recovery", "stop_condition",
    }
    for index, item in enumerate(functional):
        if not isinstance(item, dict) or not required_degradation_fields <= set(item) or set(item) - degradation_allowed:
            raise ValueError(f"functional_degradations[{index}] has missing or unknown fields")
        for field in required_degradation_fields:
            if not isinstance(item[field], str) or (field != "user_input" and not item[field].strip()):
                raise ValueError(f"functional_degradations[{index}].{field} is invalid")
        if item["evidence_label"] not in EVIDENCE_LABELS:
            raise ValueError(
                f"functional_degradations[{index}].evidence_label must be one of {sorted(EVIDENCE_LABELS)}"
            )
        covered.add(item["capability"])
    if declared_capabilities - covered:
        raise ValueError(f"Missing functional degradation for capabilities: {sorted(declared_capabilities - covered)}")
    if covered - declared_capabilities:
        raise ValueError(f"Functional degradation references undeclared capabilities: {sorted(covered - declared_capabilities)}")
    seen: set[str] = set()
    for index, dependency in enumerate(dependencies):
        if not isinstance(dependency, dict):
            raise ValueError(f"dependencies[{index}] must be an object")
        if set(dependency) - dependency_allowed:
            raise ValueError(f"dependencies[{index}] contains unknown fields: {sorted(set(dependency) - dependency_allowed)}")
        dependency_id = dependency.get("id")
        if not isinstance(dependency_id, str) or not dependency_id or dependency_id in seen:
            raise ValueError(f"dependencies[{index}].id is missing or duplicated")
        seen.add(dependency_id)
        dependency_capabilities = dependency.get("capabilities")
        if not isinstance(dependency_capabilities, list) or not dependency_capabilities:
            raise ValueError(f"dependencies[{dependency_id}].capabilities must be a non-empty array")
        unknown = set(dependency_capabilities) - declared_capabilities
        if unknown:
            raise ValueError(f"Dependency {dependency_id} references undeclared capabilities: {sorted(unknown)}")
        checks = dependency.get("checks")
        if not isinstance(checks, list) or not checks or not all(isinstance(item, dict) for item in checks):
            raise ValueError(f"Dependency {dependency_id} checks must be a non-empty array of objects")
        required_checks = 0
        check_types: set[str] = set()
        for check in checks:
            if set(check) - check_allowed:
                raise ValueError(f"Dependency {dependency_id} check contains unknown fields: {sorted(set(check) - check_allowed)}")
            if check.get("type") not in VALID_TYPES or not isinstance(check.get("required"), bool):
                raise ValueError(f"Dependency {dependency_id} contains an invalid check definition")
            check_types.add(check["type"])
            if check["required"]:
                required_checks += 1
            if check.get("type") in {"auth_probe", "mcp_probe", "cli_probe"}:
                if not isinstance(check.get("target"), str) or not check["target"].strip():
                    raise ValueError(f"Dependency {dependency_id} probe check is missing target")
                if check["required"] is not True:
                    raise ValueError(f"Dependency {dependency_id} probe check must have required=true")
            if check.get("type") == "cli":
                command = str(check.get("command", ""))
                if not safe_cli_name(command) or "version_args" in check:
                    raise ValueError(f"Dependency {dependency_id} CLI check only allows a safe executable name")
            if check.get("min_version") and parse_version(str(check["min_version"])) is None:
                raise ValueError(f"Dependency {dependency_id} has invalid min_version")
            if any(field in check for field in ("auth_env", "auth_header", "auth_scheme")):
                raise ValueError(f"Dependency {dependency_id} must not send credentials to a manifest URL")
        if dependency.get("required") is True and required_checks == 0:
            raise ValueError(f"Required dependency {dependency_id} needs at least one required check")
        setup = dependency.get("setup")
        required_setup = {
            "official_home_url", "official_docs_url", "steps",
            "verify", "security", "verified_at", "applies_to_version",
        }
        if not isinstance(setup, dict) or not required_setup <= set(setup) or set(setup) - setup_allowed:
            raise ValueError(f"Dependency {dependency_id} setup object has missing or unknown fields")
        for field in ("official_home_url", "official_docs_url", "download_url", "login_url", "credential_url"):
            if field in setup and (not isinstance(setup[field], str) or not setup[field].startswith("https://")):
                raise ValueError(f"Dependency {dependency_id} setup.{field} must be an HTTPS URL")
        auth_type = dependency.get("auth_type")
        if auth_type not in {"none", "browser-login", "token", "api-key", "oauth", "service-account"}:
            raise ValueError(f"Dependency {dependency_id} has invalid auth_type")
        if auth_type != "none":
            for field in ("login_url", "console_path", "credential_storage", "rotate_or_revoke"):
                if field not in setup or setup[field] in ("", []):
                    raise ValueError(f"Dependency {dependency_id} missing auth setup field: {field}")
        if auth_type in {"token", "api-key", "oauth", "service-account"}:
            for field in ("credential_url", "scopes"):
                if field not in setup or setup[field] in ("", []):
                    raise ValueError(f"Dependency {dependency_id} missing credential setup field: {field}")
        if auth_type != "none" and "auth_probe" not in check_types:
            raise ValueError(f"Authenticated dependency {dependency_id} must include an auth_probe check")
        if dependency.get("type") == "mcp" and not {"mcp", "mcp_probe"} <= check_types:
            raise ValueError(f"MCP dependency {dependency_id} must include both mcp and mcp_probe checks")
        if dependency.get("type") == "cli" and not {"cli", "cli_probe"} <= check_types:
            raise ValueError(f"CLI dependency {dependency_id} must include both cli and cli_probe checks")
        if dependency.get("type") == "api" and not ({"url", "auth_probe"} & check_types):
            raise ValueError(f"API dependency {dependency_id} must include a url or auth_probe check")
        degradations = dependency.get("degradation")
        if not isinstance(degradations, list) or not degradations:
            raise ValueError(f"Dependency {dependency_id} is missing degradation entries")
        degradation_capabilities: set[str] = set()
        for degradation in degradations:
            if not isinstance(degradation, dict) or not required_degradation_fields <= set(degradation) or set(degradation) - degradation_allowed:
                raise ValueError(f"Dependency {dependency_id} degradation entry has missing or unknown fields")
            for field in required_degradation_fields:
                if not isinstance(degradation[field], str) or (field != "user_input" and not degradation[field].strip()):
                    raise ValueError(f"Dependency {dependency_id} degradation.{field} is invalid")
            if degradation["evidence_label"] not in EVIDENCE_LABELS:
                raise ValueError(
                    f"Dependency {dependency_id} degradation.evidence_label must be one of {sorted(EVIDENCE_LABELS)}"
                )
            degradation_capabilities.add(degradation["capability"])
        unknown_degradation = degradation_capabilities - set(dependency_capabilities)
        missing_degradation = set(dependency_capabilities) - degradation_capabilities
        if unknown_degradation:
            raise ValueError(f"Dependency {dependency_id} degradation references unmapped capabilities: {sorted(unknown_degradation)}")
        if missing_degradation:
            raise ValueError(f"Dependency {dependency_id} degradation missing capabilities: {sorted(missing_degradation)}")


def external_probe(dependency_id: str, item: dict[str, Any], probe_results: dict[str, Any]) -> dict[str, Any]:
    check_id = str(item.get("id", ""))
    dependency_results = probe_results.get(dependency_id)
    evidence = dependency_results.get(check_id) if isinstance(dependency_results, dict) else None
    if not isinstance(evidence, dict):
        return {
            "status": "unavailable",
            "reason_code": "probe_required",
            "detail": "Requires a minimal read-only probe result from the trusted host",
        }
    status = evidence.get("status")
    reason = evidence.get("reason_code")
    check_type = evidence.get("check_type")
    target = evidence.get("target")
    checked_at = evidence.get("checked_at")
    valid_pair = (status == "ready" and reason == "ok") or (
        status in {"missing", "unavailable"} and reason in PROBE_REASON_CODES - {"ok"}
    )
    if (
        not valid_pair
        or check_type != item.get("type")
        or target != item.get("target")
        or not isinstance(checked_at, str)
        or not checked_at.endswith("Z")
    ):
        return {
            "status": "unavailable",
            "reason_code": "configuration_invalid",
            "detail": "External probe result does not match dependency, check type, or target",
        }
    return {
        "status": status,
        "reason_code": str(reason),
        "detail": f"Loaded sanitized probe result recorded at {checked_at}",
    }


def url_probe(item: dict[str, Any], timeout: int, retries: int) -> tuple[str, str]:
    url = str(item.get("url", ""))
    if not url.startswith("https://"):
        return "unavailable", "configuration_invalid"
    method = str(item.get("method", "HEAD")).upper()
    if method not in {"HEAD", "GET"}:
        return "unavailable", "configuration_invalid"
    headers = {"User-Agent": "Skill-Engineer-Env-Check/2"}
    expected = item.get("expected_status", [200, 204])
    attempts = max(1, min(retries + 1, 3))
    for attempt in range(attempts):
        try:
            request = urllib.request.Request(url, method=method, headers=headers)
            with urllib.request.urlopen(request, timeout=timeout) as response:
                code = response.status
            return ("ready", "ok") if code in expected else ("unavailable", "service_error")
        except urllib.error.HTTPError as exc:
            if exc.code == 401:
                return "unavailable", "auth_expired_or_invalid"
            if exc.code == 403:
                return "unavailable", "permission_denied"
            if exc.code == 429:
                return "unavailable", "quota_or_rate_limit"
            if exc.code >= 500 and attempt + 1 < attempts:
                continue
            return "unavailable", "service_error"
        except (urllib.error.URLError, TimeoutError):
            if attempt + 1 < attempts:
                continue
            return "unavailable", "network_or_timeout"
    return "unavailable", "service_error"


def check_item(
    dependency_id: str,
    item: dict[str, Any],
    *,
    allow_network: bool,
    timeout: int,
    retries: int,
    probe_results: dict[str, Any],
    allowed_roots: tuple[Path, ...] = (),
    mcp_configs: tuple[Path, ...] = (),
) -> dict[str, Any]:
    check_type = item.get("type")
    result: dict[str, Any] = {
        "id": item.get("id", check_type),
        "type": check_type,
        "required": bool(item.get("required", True)),
        "status": "unavailable",
        "reason_code": "configuration_invalid",
        "detail": "Invalid check definition",
    }

    if check_type == "env":
        name = str(item.get("name", ""))
        configured = bool(name and os.environ.get(name, "").strip())
        result.update(
            status="ready" if configured else "missing",
            reason_code="ok" if configured else "credential_missing",
            detail=f"Environment variable {name} is {'set' if configured else 'not set'}",
        )
        return result

    if check_type == "file":
        raw = str(item.get("path", ""))
        path, display = scope_check_path(raw, allowed_roots)
        if path is None:
            result.update(
                status="unavailable",
                reason_code="configuration_invalid",
                detail=f"{PATH_SCOPE_MESSAGE}: {display or 'undeclared path'}",
            )
            return result
        exists = path.exists()
        result.update(
            status="ready" if exists else "missing",
            reason_code="ok" if exists else "file_missing",
            detail=f"Path {display} {'exists' if exists else 'does not exist'}",
        )
        return result

    if check_type == "json_field":
        raw = str(item.get("path", ""))
        field = str(item.get("field", ""))
        path, display = scope_check_path(raw, allowed_roots)
        if path is None:
            result.update(
                status="unavailable",
                reason_code="configuration_invalid",
                detail=f"{PATH_SCOPE_MESSAGE}: {display or 'undeclared path'}",
            )
            return result
        if not path.is_file():
            result.update(
                status="missing",
                reason_code="file_missing",
                detail=f"JSON config not found: {display}",
            )
            return result
        try:
            present = nested_field(load_json(path), field)
        except (OSError, UnicodeError, json.JSONDecodeError, ValueError):
            result.update(
                status="unavailable",
                reason_code="configuration_invalid",
                detail=f"JSON config could not be parsed: {display}",
            )
            return result
        result.update(
            status="ready" if present else "missing",
            reason_code="ok" if present else "field_missing",
            detail=f"Config field {field} is {'present' if present else 'missing'}",
        )
        return result

    if check_type == "mcp":
        server = str(item.get("server", ""))
        if not mcp_configs:
            result.update(
                status="unavailable",
                reason_code="configuration_invalid",
                detail="No MCP config path configured; pass --platform <name> or --mcp-config <path>",
            )
            return result
        existing = [cfg for cfg in mcp_configs if cfg.is_file()]
        if not existing:
            result.update(
                status="missing",
                reason_code="mcp_not_registered",
                detail="No MCP configuration file found for the selected platform",
            )
            return result
        parse_errors = 0
        for cfg in existing:
            try:
                config = load_json(cfg)
            except (OSError, UnicodeError, json.JSONDecodeError, ValueError):
                parse_errors += 1
                continue
            servers = config.get("mcpServers", {})
            if isinstance(servers, dict) and server in servers:
                result.update(
                    status="ready",
                    reason_code="ok",
                    detail=f"MCP server {server} is registered; live readiness depends on mcp_probe",
                )
                return result
        if parse_errors == len(existing):
            result.update(
                status="unavailable",
                reason_code="configuration_invalid",
                detail="MCP configuration file(s) could not be parsed",
            )
        else:
            result.update(
                status="missing",
                reason_code="mcp_not_registered",
                detail=f"MCP server {server} is not registered in checked config(s)",
            )
        return result

    if check_type == "python":
        minimum = parse_version(str(item.get("min_version", "")))
        current = sys.version_info[:3]
        ready = minimum is None or current >= minimum
        result.update(
            status="ready" if ready else "unavailable",
            reason_code="ok" if ready else "version_incompatible",
            detail=f"Python {current[0]}.{current[1]}.{current[2]}; minimum required {item.get('min_version', 'unspecified')}",
        )
        return result

    if check_type == "cli":
        command = str(item.get("command", ""))
        if not safe_cli_name(command):
            return result
        executable = shutil.which(command)
        if not executable:
            result.update(
                status="missing",
                reason_code="cli_missing",
                detail=f"CLI {command} is not installed or not on PATH",
            )
            return result
        result.update(
            status="ready",
            reason_code="ok",
            detail=f"CLI {command} found on PATH; version and auth depend on cli_probe",
        )
        return result

    if check_type in {"auth_probe", "mcp_probe", "cli_probe"}:
        result.update(**external_probe(dependency_id, item, probe_results))
        return result

    if check_type == "url":
        if not allow_network:
            result.update(
                status="unavailable",
                reason_code="network_probe_not_enabled",
                detail="Network probing is disabled; pass --network to allow anonymous HTTPS checks",
            )
            return result
        status, reason = url_probe(item, timeout, retries)
        result.update(
            status=status,
            reason_code=reason,
            detail=f"HTTPS probe result: {reason}",
        )
        return result

    return result


def select_dependencies(manifest: dict[str, Any], capabilities: set[str]) -> list[dict[str, Any]]:
    dependencies = manifest["dependencies"]
    if not capabilities:
        return dependencies
    declared = set(manifest["capabilities"])
    unknown = capabilities - declared
    if unknown:
        raise ValueError(f"Requested undeclared capabilities: {sorted(unknown)}")
    selected = [dependency for dependency in dependencies if capabilities & set(dependency["capabilities"])]
    if not selected:
        raise ValueError("Requested capabilities are not mapped to any dependency")
    return selected


def dependency_status(check_results: list[dict[str, Any]]) -> str:
    required = [item for item in check_results if item["required"]]
    optional = [item for item in check_results if not item["required"]]
    if any(item["status"] == "missing" for item in required):
        return "missing"
    if any(item["status"] == "unavailable" for item in required):
        return "unavailable"
    if any(item["status"] != "ready" for item in optional):
        return "partial"
    return "ready"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Read-only environment checker for a dependency-aware Skill")
    parser.add_argument(
        "--manifest",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "skill-dependencies.json",
    )
    parser.add_argument(
        "--capability",
        action="append",
        default=[],
        help="Capability required for the current request (repeatable)",
    )
    parser.add_argument(
        "--platform",
        choices=VALID_PLATFORMS,
        default="generic",
        help="Agent platform preset used to locate MCP configs (default: generic)",
    )
    parser.add_argument(
        "--mcp-config",
        type=Path,
        action="append",
        default=[],
        help="Explicit MCP config JSON path (repeatable; overrides --platform preset)",
    )
    parser.add_argument(
        "--network",
        action="store_true",
        help="Allow anonymous read-only HTTPS health probes declared in the manifest",
    )
    parser.add_argument(
        "--probe-results",
        type=Path,
        help="Sanitized host-generated JSON containing auth_probe/mcp_probe/cli_probe results",
    )
    parser.add_argument(
        "--allow-path-root",
        type=Path,
        action="append",
        default=[],
        help="Explicit external root directory permitted for file/json_field checks (repeatable)",
    )
    parser.add_argument("--timeout", type=int, default=10)
    parser.add_argument("--retries", type=int, default=1)
    args = parser.parse_args(argv)

    try:
        manifest = load_json(args.manifest)
        validate_manifest(manifest)
        dependencies = select_dependencies(manifest, set(args.capability))
        probe_results = load_json(args.probe_results) if args.probe_results else {}
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
        print(json.dumps({"status": "unavailable", "reason_code": "manifest_error", "error": str(exc)}, ensure_ascii=False, indent=2))
        return 2

    results = []
    allowed_roots = allowed_check_roots(args.allow_path_root)
    mcp_configs = resolve_mcp_configs(args.platform, args.mcp_config)
    has_required_missing = False
    has_required_unavailable = False
    has_optional_problem = False

    for dependency in dependencies:
        check_results = [
            check_item(
                dependency["id"],
                item,
                allow_network=args.network,
                timeout=max(1, min(args.timeout, 30)),
                retries=max(0, min(args.retries, 2)),
                probe_results=probe_results,
                allowed_roots=allowed_roots,
                mcp_configs=mcp_configs,
            )
            for item in dependency["checks"]
        ]
        status = dependency_status(check_results)
        dependency_required = bool(dependency["required"])
        if dependency_required and status == "missing":
            has_required_missing = True
        elif dependency_required and status == "unavailable":
            has_required_unavailable = True
        elif status in {"missing", "unavailable", "partial"}:
            has_optional_problem = True
        failures = [item for item in check_results if item["status"] != "ready"]
        item = {
            "id": dependency["id"],
            "type": dependency["type"],
            "required": dependency_required,
            "capabilities": dependency["capabilities"],
            "status": status,
            "checks": failures if failures else [{"id": check["id"], "status": "ready", "reason_code": "ok"} for check in check_results],
        }
        if status == "missing" and dependency_required:
            item["setup"] = filtered_setup(dependency["setup"])
        elif status in {"unavailable", "partial", "missing"}:
            item["degradation"] = dependency["degradation"]
        results.append(item)

    if has_required_missing:
        overall = "needs_setup"
    elif has_required_unavailable:
        overall = "unavailable"
    elif has_optional_problem:
        overall = "partial"
    else:
        overall = "ready"

    visible_results = results if overall == "ready" else [item for item in results if item["status"] != "ready"]
    affected_capabilities = {capability for item in visible_results for capability in item["capabilities"]}
    visible_functional_degradations = (
        [item for item in manifest["functional_degradations"] if item["capability"] in affected_capabilities]
        if overall != "ready"
        else []
    )
    output = {
        "status": overall,
        "platform": args.platform,
        "requested_capabilities": args.capability,
        "dependencies": visible_results,
        "functional_degradations": visible_functional_degradations,
        "next_action": {
            "ready": "Skip setup guidance and continue with the normal workflow",
            "partial": "Continue available capabilities and note impacted features and fallbacks",
            "needs_setup": "Show setup steps only for missing required items, then re-check",
            "unavailable": "Report structured failure cause, recovery steps, and safe fallbacks",
        }[overall],
    }
    print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0 if overall in {"ready", "partial"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
