---
name: env-example-sync
description: "Compare .env and .env.example variable names safely without exposing secret values. Use when checking env drift, updating .env.example, or validating required keys before release."
version: 1.0.0
---

# Env Example Sync

Compare `.env` and `.env.example` variable names deterministically **without ever printing secret values**.

## When to Use

- Auditing whether `.env.example` is missing keys added in a local `.env`.
- Catching obsolete keys still documented in `.env.example`.
- Generating a redacted JSON diff report in CI or pre-commit checks.

## Command

```bash
python3 -B scripts/sync_env.py --env .env --example .env.example
```

## Output Contract

- Always emits JSON containing `redacted: true`, `missing_in_example`, `extra_in_example`, and `in_sync`.
- Exits `0` when keys match, `1` when drift is detected.
- Never echoes values from `.env` or `.env.example`.
