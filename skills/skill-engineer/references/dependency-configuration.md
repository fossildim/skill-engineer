# Dependency Configuration, Env Checks & Degradation

Use this guide when a Skill relies on MCP servers, CLIs, APIs, accounts, local tools, runtimes, network access, or specific permissions.

## 1. Dependency Manifest (`skill-dependencies.json`)

Map each dependency separately with these required fields: `id` (`kebab-case`), `type` (`mcp`, `cli`, `api`, `account`, `local-tool`, `runtime`, `model`, `network`, `permission`), `required`, `auth_type`, `capabilities`, `checks`, `setup`, and `degradation`.

Also include `functional_degradations` covering every declared capability so single-feature failures degrade cleanly without declaring the whole Skill broken.

Use English `evidence_label` enum values: `verified`, `partial`, `inferred`, or `unverified`.

## 2. Setup Guide Requirements (`references/setup-guide.md`)

For each dependency requiring install, login, or credentials, document:

1. Name, purpose, and affected capabilities.
2. Supported versions, OS, and prerequisites.
3. Official homepage, docs, and download URLs (`https://`).
4. Official login and token/API-key/OAuth console URLs.
5. Exact post-login console navigation path and minimum scopes.
6. Secure storage (env var, secret manager, OS keychain — never source code or chat).
7. Minimal read-only verification command.
8. Expiry, permission, quota, rotation, and revocation steps.
9. Verification date (`YYYY-MM-DD`) and applicable version.

Never ask users to paste raw tokens, API keys, passwords, cookies, or private keys into chat. Mark unverified URLs/steps honestly instead of guessing.

## 3. Read-Only Environment Checker (`scripts/check_environment.py`)

Copy unmodified from `assets/dependency-kit/check_environment.py` (keeps the SHA-256 pinned in `skill_ops.py` and `checksums.txt`). Run with `--platform <name>` or explicit `--mcp-config <path>`:

| Check Type | What It Validates |
|---|---|
| `env` | Env var exists and is non-empty (never echoes its value) |
| `file` | File/directory exists inside package root or `--allow-path-root` |
| `json_field` | JSON key path exists and is non-empty inside scoped roots |
| `cli` | Safe executable name found on `PATH` (version/auth via `cli_probe`) |
| `mcp` | Server registered in platform MCP config (live check via `mcp_probe`) |
| `python` | Running interpreter meets `min_version` |
| `url` | Optional anonymous HTTPS HEAD/GET probe (`--network` flag required) |
| `auth_probe` / `mcp_probe` / `cli_probe` | Sanitized host-generated results via `--probe-results` |

**Path scoping anti-oracle rule**: `file` and `json_field` refuse paths outside the Skill package unless the user explicitly passes `--allow-path-root <dir>`. Out-of-scope paths return `unavailable` with a masked tail (`.../name`).

## 4. Four Readiness States

| Status | Meaning | Action |
|---|---|---|
| `ready` | All required and requested optional deps pass | Skip setup guide and run normal workflow |
| `partial` | Core works; optional dep unavailable | Continue and disclose impacted features/fallbacks |
| `needs_setup` | Required dep missing | Show setup steps **only** for missing items, then re-check |
| `unavailable` | Configured but failing (auth, quota, outage, version) | Report reason code, recovery steps, and safe fallbacks |

## 5. Degradation Contract

Every degradation entry defines: `capability`, `trigger`, `fallback`, `user_input`, `limitations`, `evidence_label`, `recovery`, and `stop_condition`. Never fill missing live data with guesses.

## 6. Acceptance Scenarios

Test all-ready (`ready`), missing required CLI (`needs_setup`), missing optional MCP (`partial`), expired token (`unavailable`), timeout retry limit, user-declined setup fallback, single-feature failure, and post-setup re-check recovery.
