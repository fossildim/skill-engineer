#!/usr/bin/env python3
"""Deterministic Skill scaffolding, validation, preflight, packaging, backup, and installation."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import tempfile
import unicodedata
import uuid
import zipfile
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_SCRIPT_DIR = str(Path(__file__).resolve().parent)
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

from _ops_preflight import file_sha256, preflight_summary
from _ops_validate import (
    DEPENDENCY_KIT_BASELINE,
    DEPENDENCY_KIT_DIR,
    DESCRIPTION_MAX_CHARS,
    DESCRIPTION_MIN_CHARS,
    NAME_RE,
    PLACEHOLDER_RE,
    PLATFORM_CHOICES,
    VERSION_RE,
    WINDOWS_RESERVED,
    collect_validate_warnings,
    copy_snapshot,
    emit,
    excluded,
    fail,
    is_link_like,
    iter_files,
    parse_frontmatter,
    platform_policy,
    tree_digest,
    validate_skill,
    within,
    write_utf8_lf,
)


def _title_from_slug(slug: str) -> str:
    return " ".join(part.capitalize() for part in slug.split("-"))


def _init_skill_body(name: str, tier: str) -> str:
    title = _title_from_slug(name)
    base = [
        f"# {title}",
        "",
        "## Outcome Contract",
        "",
        f"- **Outcome**: Complete the `{name}` workflow with verifiable, repeatable results.",
        "- **Done when**: Every required check below passes and residual gaps are reported explicitly.",
        "- **Evidence**: Command output, inspected files, or structured artifacts produced in this session.",
        "- **Not for**: Unrelated general Q&A or out-of-scope edits.",
        "",
        "## Question Budget",
        "",
        "Infer defaults from context first and state a one-line plan before starting. Ask at most one compact question only when two or more key inputs are genuinely ambiguous.",
        "",
        "## Workflow",
        "",
        "1. Inspect inputs and confirm the exact scope and target paths.",
        "2. Run the smallest deterministic step that satisfies the request.",
        "3. Verify outputs against the checklist below and disclose any unverified items.",
        "",
        "## Gotchas",
        "",
        "| Symptom | Rule |",
        "|---|---|",
        "| Missing required input | State what is missing and ask once instead of guessing |",
        "| Silent partial output | Report unexecuted checks and degraded steps explicitly |",
        "",
    ]
    if tier == "standard":
        base.extend([
            "## Helper Script",
            "",
            "```bash",
            "python3 -B scripts/run.py --help",
            "```",
            "",
            "## References",
            "",
            "- `@references/checklist.md`",
            "",
        ])
    elif tier == "full":
        base.extend([
            "## Environment Readiness",
            "",
            "Run `python3 -B scripts/check_environment.py --platform generic` before the main workflow and follow its reported status (`ready`, `partial`, `needs_setup`, `unavailable`).",
            "",
            "## References",
            "",
            "- `@references/setup-guide.md`",
            "",
        ])
    base.extend([
        "## Verification",
        "",
        "- [ ] Core output matches the Outcome Contract above.",
        "- [ ] No secrets, hardcoded absolute paths, or placeholder text remain.",
    ])
    return "\n".join(base) + "\n"


def _init_standard_script(name: str) -> str:
    return (
        '#!/usr/bin/env python3\n'
        f'"""Deterministic helper CLI skeleton for {name} (Python 3.9+ stdlib only)."""\n\n'
        "from __future__ import annotations\n\n"
        "import argparse\n"
        "import json\n"
        "from pathlib import Path\n\n\n"
        "def build_parser() -> argparse.ArgumentParser:\n"
        f'    parser = argparse.ArgumentParser(description="Helper CLI for {name}")\n'
        '    parser.add_argument("--input", type=Path, help="Optional input path to inspect")\n'
        '    parser.add_argument("--json", action="store_true", help="Emit JSON output")\n'
        "    return parser\n\n\n"
        "def main() -> int:\n"
        "    args = build_parser().parse_args()\n"
        "    payload = {\n"
        '        "ok": True,\n'
        f'        "skill": "{name}",\n'
        '        "input_exists": bool(args.input and args.input.exists()),\n'
        "    }\n"
        "    if args.json:\n"
        "        print(json.dumps(payload, ensure_ascii=False, indent=2))\n"
        "    else:\n"
        '        print(f"{payload[\'skill\']}: ok={payload[\'ok\']} input_exists={payload[\'input_exists\']}")\n'
        "    return 0\n\n\n"
        'if __name__ == "__main__":\n'
        "    raise SystemExit(main())\n"
    )


def _init_standard_checklist(name: str) -> str:
    return (
        f"# {_title_from_slug(name)} Checklist\n\n"
        "- Confirm the input path exists and stays inside the allowed workspace.\n"
        "- Keep scripts pure Python 3.9+ standard library with explicit UTF-8 I/O.\n"
        "- Test helper scripts in an isolated temporary directory before packaging.\n"
        "- Report both verified checks and unexecuted items honestly.\n"
    )


def _init_full_manifest() -> dict[str, Any]:
    return {
        "schema_version": "1",
        "capabilities": ["core-workflow"],
        "dependencies": [],
        "functional_degradations": [
            {
                "capability": "core-workflow",
                "trigger": "Required local tool or external service is unavailable",
                "fallback": "Run local read-only guidance and report missing prerequisites clearly",
                "user_input": "Provide local input files or install the missing prerequisite",
                "limitations": "Automated external actions are skipped until prerequisites pass",
                "evidence_label": "verified",
                "recovery": "Follow references/setup-guide.md and rerun scripts/check_environment.py",
                "stop_condition": "Stop and report if authentication or permission remains denied",
            }
        ],
    }


def _init_full_setup_guide(name: str) -> str:
    return (
        f"# {_title_from_slug(name)} Setup Guide\n\n"
        "Follow these steps only when `scripts/check_environment.py` reports `needs_setup`, `partial`, or `unavailable`.\n\n"
        "## Prerequisites & Verification\n\n"
        "- Confirm Python 3.9+ is installed locally.\n"
        "- Run `python3 -B scripts/check_environment.py --platform generic` to verify readiness.\n\n"
        "## Security, Storage & Recovery\n\n"
        "- Store any future API keys or tokens in environment variables or OS keychains, never inside Skill files.\n"
        "- Grant minimal required scopes only and document rotation and revocation paths when adding external credentials.\n"
        "- If a prerequisite fails after setup, stop and report the exact blocker and fallback path.\n"
    )


def command_init(args: argparse.Namespace) -> int:
    """Scaffold a clean, zero-placeholder Skill directory for lite, standard, or full tier."""
    policy = platform_policy(args.platform)
    name = args.name.strip()
    if not NAME_RE.fullmatch(name) or len(name) > 64:
        return fail("name must be 1-64 chars of kebab-case")
    if not VERSION_RE.fullmatch(args.version):
        return fail("version must be strict SemVer MAJOR.MINOR.PATCH")
    description = (args.description or (
        f"Execute the reusable {name} workflow with clear contracts and checks. "
        "Use when running this task; not for unrelated Q&A."
    )).strip()
    if len(description) < DESCRIPTION_MIN_CHARS or len(description) > DESCRIPTION_MAX_CHARS:
        return fail(f"description must be {DESCRIPTION_MIN_CHARS}-{DESCRIPTION_MAX_CHARS} chars")
    out_root = args.out.expanduser()
    if out_root.exists() and is_link_like(out_root):
        return fail("Output parent directory cannot be a link or reparse point")
    out_root.mkdir(parents=True, exist_ok=True)
    out_root = out_root.resolve()
    target = out_root / name
    if target.exists() or is_link_like(target):
        return fail(f"Target already exists; refusing to overwrite: {target}")

    created: list[str] = []
    stage_root = Path(tempfile.mkdtemp(prefix=f".{name}-init-", dir=out_root))
    staged = stage_root / name
    try:
        staged.mkdir()
        fm_lines = [
            "---",
            f"name: {name}",
            f"description: {json.dumps(description, ensure_ascii=False)}",
            f"version: {args.version}",
        ]
        if policy["require_agent_created"]:
            fm_lines.append("agent_created: true")
        fm_lines.extend(["---", "", _init_skill_body(name, args.tier)])
        write_utf8_lf(staged / "SKILL.md", "\n".join(fm_lines))
        created.append("SKILL.md")

        if args.tier == "standard":
            (staged / "scripts").mkdir()
            (staged / "references").mkdir()
            write_utf8_lf(staged / "scripts" / "run.py", _init_standard_script(name))
            write_utf8_lf(staged / "references" / "checklist.md", _init_standard_checklist(name))
            created.extend(["scripts/run.py", "references/checklist.md"])
        elif args.tier == "full":
            (staged / "scripts").mkdir()
            (staged / "references").mkdir()
            manifest_text = json.dumps(_init_full_manifest(), ensure_ascii=False, indent=2) + "\n"
            write_utf8_lf(staged / "skill-dependencies.json", manifest_text)
            write_utf8_lf(staged / "references" / "setup-guide.md", _init_full_setup_guide(name))
            created.extend(["skill-dependencies.json", "references/setup-guide.md"])
            kit_checker = Path(__file__).resolve().parent.parent.joinpath(*DEPENDENCY_KIT_DIR, "check_environment.py")
            if kit_checker.is_file():
                shutil.copy2(kit_checker, staged / "scripts" / "check_environment.py")
                created.append("scripts/check_environment.py")
            else:
                return fail(f"Bundled dependency-kit checker not found: {kit_checker}", 1)

        issues = validate_skill(
            staged,
            require_agent_created=policy["require_agent_created"],
            require_version=policy["require_version"],
        )
        if issues:
            emit({"ok": False, "error": "Scaffolded Skill failed validation", "issues": [asdict(item) for item in issues]}, error=True)
            return 1
        os.rename(staged, target)
        warnings = collect_validate_warnings(target)
        emit({
            "ok": True,
            "skill": name,
            "tier": args.tier,
            "platform": args.platform,
            "path": str(target),
            "files": created,
            "warnings": [asdict(item) for item in warnings],
        })
        return 0
    finally:
        if stage_root.exists():
            shutil.rmtree(stage_root, ignore_errors=True)


def command_validate(args: argparse.Namespace) -> int:
    policy = platform_policy(args.platform)
    require_agent = False if args.packaged else policy["require_agent_created"]
    require_version = policy["require_version"]
    issues = validate_skill(
        args.skill_dir,
        require_agent_created=require_agent,
        require_version=require_version,
    )
    warnings = collect_validate_warnings(args.skill_dir)
    emit(
        {
            "ok": not issues,
            "platform": args.platform,
            "skill_dir": str(args.skill_dir),
            "issues": [asdict(item) for item in issues],
            "warnings": [asdict(item) for item in warnings],
        }
    )
    return 1 if issues else 0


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
    if len(args.description.strip()) < DESCRIPTION_MIN_CHARS or len(args.description.strip()) > DESCRIPTION_MAX_CHARS:
        return fail(f"description must be {DESCRIPTION_MIN_CHARS}-{DESCRIPTION_MAX_CHARS} chars")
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
        warnings = collect_validate_warnings(target)
        emit({"ok": True, "skill": name, "platform": args.platform, "path": str(target), "digest": tree_digest(target), "warnings": [asdict(item) for item in warnings]})
        return 0
    finally:
        if stage_root.exists():
            shutil.rmtree(stage_root, ignore_errors=True)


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
    warn_count = len(v.get("warnings", []))
    warn_suffix = f", {warn_count} warning(s)" if warn_count else ""
    lines = [
        f"Skill Engineer Doctor: {report['skill_dir']}",
        f"Platform: {report['platform']}",
        f"Overall: {report['overall'].upper()}",
        "",
        f"[{'PASS' if v['ok'] else 'FAIL'}] validate: {len(v['issues'])} issue(s){warn_suffix}",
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
    for warn in v.get("warnings", []):
        loc = f":{warn['line']}" if warn.get("line") else ""
        lines.append(f"  - validate [WARN {warn['code']}] {warn['path']}{loc}: {warn['message']}")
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
    warnings = collect_validate_warnings(args.skill_dir)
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
            "validate_warnings": len(warnings),
            "checksum_problems": len(checksums_result["problems"]),
            "preflight_status": preflight_result["static_scan_status"],
            "preflight_coverage": preflight_result["coverage"],
            "preflight_high": preflight_result["summary"]["high"],
            "preflight_medium": preflight_result["summary"]["medium"],
        },
        "validate": {
            "ok": not issues,
            "issues": [asdict(item) for item in issues],
            "warnings": [asdict(item) for item in warnings],
        },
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

    init_parser = subparsers.add_parser("init", help="Scaffold a clean starter Skill for lite, standard, or full tier")
    init_parser.add_argument("name")
    init_parser.add_argument("--tier", choices=("lite", "standard", "full"), default="lite", help="Starter complexity tier (default: lite)")
    init_parser.add_argument("--out", required=True, type=Path, help="Parent directory where <name>/ will be created")
    init_parser.add_argument("--description", help="Optional trigger description (recommended 120-320 chars)")
    init_parser.add_argument("--platform", choices=PLATFORM_CHOICES, default="generic", help="Target platform preset (default: generic)")
    init_parser.add_argument("--version", default="1.0.0")
    init_parser.set_defaults(func=command_init)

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
