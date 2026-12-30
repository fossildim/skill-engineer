# Platform Compatibility & Conventions

## 1. Open-Standard Default & Platform Presets

`skill-engineer` defaults to the open **AgentSkills** layout (`--platform generic`) and provides optional presets for major clients:

| `--platform` | Default Install Root | Default State Dir | `agent_created` | `version` | Default MCP Config Lookup |
|---|---|---|---|---|---|
| `generic` *(default / ChatGPT ZIP)* | *(requires `--install-root`)* | `~/.skill-engineer` | optional | optional (SemVer if set) | `--mcp-config` only |
| `antigravity` | `~/.gemini/antigravity/skills` | `~/.skill-engineer` | optional | optional | `~/.gemini/antigravity/mcp_config.json` |
| `codex` | `~/.codex/skills` | `~/.skill-engineer` | optional | optional | `~/.codex/mcp.json` |
| `cursor` | `~/.cursor/skills` | `~/.skill-engineer` | optional | optional | `~/.cursor/mcp.json` |
| `workbuddy` | `~/.workbuddy/skills` | `~/.workbuddy/.skill-engineer` | **required (`true`)** | **required (SemVer)** | `~/.workbuddy/mcp.json` |
| `claude` | `~/.claude/skills` | `~/.skill-engineer` | optional | optional | `~/.claude.json`, `~/.claude/mcp.json` |

*Note*: Legacy WorkBuddy installations created by older tooling may store backups under `~/.workbuddy/.skill-smith`. Pass `--state-dir` explicitly when inspecting legacy backups.

## 2. Runtime & Standard Library Baseline

- **Python**: `3.9+` (standard library only — zero third-party packages).
- Avoid Python 3.10+ APIs such as `Path.write_text(..., newline="\n")`; use `open(..., "w", encoding="utf-8", newline="\n")` or `write_utf8_lf()`.
- Always pass explicit `encoding="utf-8"` (or `utf-8-sig` on reads) for Windows GBK/cp1252 safety.
- Use `pathlib.Path` and `Path.home()` rather than hardcoded usernames, drive letters, or platform-specific absolute paths.

## 3. Frontmatter YAML Subset

The stdlib parser in `scripts/_ops_validate.py` supports:

- Flat single-line `key: value` entries (strings, quoted strings, booleans).
- Folded and literal multiline block scalars (`>`, `>-`, `|`, `|-`), e.g., multi-line `description`.
- One-level indented mappings (e.g., AgentSkills `metadata:` block).
- One-level YAML string lists (e.g., `paths:` or `tags:` blocks using `- item`).

**Optional client extensions**: fields such as `when_to_use` (extra trigger phrasing) and `paths` (file-type or directory scope) pass validation cleanly on `generic` and are recognized by clients that support them; clients that ignore unknown frontmatter keys still load `name` and `description`.

**Not supported** (documented limitation): YAML anchors/aliases, nested mappings deeper than one level, and lists of objects. Keep frontmatter concise and verify with `skill_ops.py validate` (or run `skill_ops.py doctor` for a combined validate + checksums + preflight health check).

## 4. Versioning & Safe Upgrades

- New Skills start at `1.0.0` (SemVer `MAJOR.MINOR.PATCH`).
- `PATCH`: wording/bug fixes with no behavior change.
- `MINOR`: backward-compatible capabilities, scripts, or templates.
- `MAJOR`: breaking changes to inputs, outputs, structure, or requirements.
- `install` enforces strictly increasing versions when both installed and candidate Skills declare `version`. If either omits `version`, overwrite is refused unless `--allow-unversioned-overwrite` is explicitly passed.

## 5. Encoding, Archives & Delivery Disclosure

- All text and JSON files use UTF-8 (no BOM) and LF line endings.
- ZIP archives use forward slashes (`/`), reject Windows reserved names, path traversal, and NFC casefold collisions.
- In delivery summaries, list target platform, Python requirement, external dependencies, verified OSes, unverified OSes, and degradation behavior.
