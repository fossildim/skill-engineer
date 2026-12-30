# Skill Creation Standard

Follow this guide when creating or updating a Skill package. It governs **structure, metadata, and artifacts**. Pair it with `authoring-guide.md` for prose design and `description-writing.md` for trigger quality.

## Package Layout

```text
skill-name/
├── SKILL.md
├── scripts/        # deterministic, repeatable code (optional)
├── references/     # deep domain guides loaded on demand (optional)
└── assets/         # templates, schemas, static files (optional)
```

- `SKILL.md` is required and case-sensitive.
- The directory name must be `kebab-case` and match frontmatter `name` exactly.
- Create only directories the Skill actually needs — no empty folders, changelogs, or placeholder scripts.
- Keep runtime artifacts (eval workspaces, benchmarks, feedback files) **outside** the Skill directory.

## YAML Frontmatter

Core AgentSkills fields:

- `name`: 1–64 chars, lowercase letters, digits, and single hyphens (`kebab-case`).
- `description`: hard limit 20–1024 chars (**recommended 120–320 chars**; `validate` warns above 350 chars to protect startup context budget). Include what it does, when to use it, key capabilities, and a short `Not for ...` boundary.
- `version` *(optional for generic; required for WorkBuddy)*: strict SemVer `MAJOR.MINOR.PATCH`.
- `when_to_use` *(optional extension)*: extra client-side trigger hints supported by clients such as Claude Code / WorkBuddy.
- `paths` *(optional extension)*: 1-level YAML string list scoping a Skill or rule to matching file paths where supported.
- `metadata` *(optional)*: flat one-level `key: value` map supported by `skill_ops.py`.
- `agent_created` *(WorkBuddy only)*: boolean `true` for locally generated WorkBuddy Skills.

Folded (`>`, `>-`), literal (`|`, `|-`) multiline YAML block scalars, 1-level mappings (`metadata:`), and 1-level string lists (`paths:`, `tags:`) are supported by `skill_ops.py`.

## Body Constraints & Progressive Disclosure

- Keep `SKILL.md` concise and under **500 lines**. Move deep rules, schemas, and checklists into `references/`.
- Put `@`-prefixed reference loading links **only** in top-level `SKILL.md`. References never load each other.
- Single source of truth: state each rule once rather than duplicating it across files.
- Move deterministic, repeatable work into `scripts/` and document arguments, outputs, exit codes, and failure modes.
- Never include placeholders, pseudo-code, inline edit markers, or changelog sections inside Skill files.

## Generation Workflow

1. For quick starts, run `skill_ops.py init <name> --tier lite|standard|full --out <dir>` to scaffold clean, zero-placeholder files.
2. For **Lite** tier, you may also author `SKILL.md` directly (no temp body + `render` detour required). For **Standard/Full** custom bodies, write a frontmatter-free body file and run `skill_ops.py render` after requirements and write confirmations.
3. Run `skill_ops.py doctor <skill-dir> --text` (combines `validate`, `checksums`, and `preflight`).
4. Fix any issue (and review any `description_budget` warning), rerun verification, then test, package, or install.

## Dependency-Backed Skills

When a Skill requires external CLIs, MCP servers, APIs, accounts, runtimes, or permissions, bundle:

- `skill-dependencies.json`: machine-readable dependency, check, setup, and degradation map.
- `scripts/check_environment.py`: copied unmodified from `assets/dependency-kit/` (read-only, zero credential output).
- `references/setup-guide.md`: official URLs, console paths, minimal scopes, secure storage, verification, rotation, and revocation.

Check results distinguish `ready`, `partial`, `needs_setup`, and `unavailable`.

## Pre-Release Checklist

- [ ] `name` is kebab-case and matches directory name.
- [ ] `description` stays concise (recommended 120–320 chars, hard limit 20–1024) with realistic user phrases and a `Not for ...` boundary.
- [ ] `SKILL.md` body is under 500 lines (Lite 40–120, Standard 100–250, Full 150–450) with zero placeholders or history logs.
- [ ] Loading `@`-prefixed reference links appear only in top-level `SKILL.md` and resolve inside the package.
- [ ] Deterministic operations live in `scripts/` with explicit UTF-8 I/O and Python 3.9+ compatibility.
- [ ] No hardcoded user/system absolute paths (`<home>`, `~`, `Path.home()`, `tempfile` only).
- [ ] Dependencies map cleanly to capabilities and include functional fallbacks.
- [ ] Offline assets contain zero external CDNs or network calls.
