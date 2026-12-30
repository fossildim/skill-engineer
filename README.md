# Skill Engineer

> **Build, audit, benchmark, and ship reusable AgentSkills — from quick instruction packs to full dependency-backed tools — across Antigravity, Codex, ChatGPT, Cursor, WorkBuddy, and Claude Code.**

[English](README.md) · [简体中文](README.zh-CN.md)

<p align="center">
  <img src="docs/images/skill-engineer-one-pager-en.png" alt="Skill Engineer v2.1.0 One-Pager Overview" width="760">
</p>

---

## 1. Why I Built This

Writing a prompt that works once is easy. Turning a workflow you rely on every week into a **reusable Skill** — one that triggers when it should, stays silent when it shouldn't, runs scripts safely, degrades gracefully when a CLI or MCP server is missing, and *provably* beats a plain prompt — is real engineering.

The first version (`v1.2.0`) brought together evaluation ideas from Anthropic's **`skill-creator`**, authoring conventions from **`skill-writer`**, and multi-gate safety/dependency practices from **`skill-crafting`**. It worked well in daily use, but preparing it as a long-term open-source toolkit exposed clear rough edges: single-client lock-in, heavy ceremony even for simple text Skills, no unit tests, mixed-language internals, and a handful of subtle script bugs.

**`v2.1.0`** is the ground-up cleanup: zero third-party dependencies, open-standard by default, fast for small Skills, and strict when stakes are high — built both as my own "Skill factory" and for anyone else shipping reusable AgentSkills.

---

## 2. What Skill Engineer Is

In one line: **it's a self-contained meta-Skill (Python 3.9+ standard library only) covering authoring, static validation, security preflight, dependency readiness, and opt-in offline A/B evaluation.**

### Pick the Right Weight: Lite / Standard / Full

Not every Skill needs a full benchmark suite. `SKILL.md` routes you to the lightest path that fits:

```mermaid
flowchart LR
    Start["New or Existing Skill"] --> Tier{"Choose Tier"}
    Tier -->|"Instructions / refs only"| Lite["Lite: Scope -> SKILL.md -> validate -> trigger spot-check"]
    Tier -->|"With helper scripts"| Std["Standard: render -> doctor + isolated test -> package"]
    Tier -->|"Deps / evals / release"| Full["Full: 3-Gate -> Dependency Kit -> 5-Phase Review -> A/B Eval -> Install"]
```

### How It Compares to Upstream `skill-creator`

| Area | Upstream `skill-creator` | `skill-engineer` v2.1.0 |
|---|---|---|
| Authoring & trigger tuning | ✅ | ✅ + `Lite` / `Standard` / `Full` fast-tracks |
| Platform support | Single-client oriented | ✅ Open-standard `generic` default (incl. portable ChatGPT ZIP) + Antigravity, Codex, Cursor, WorkBuddy, Claude Code presets |
| Static checks & health report | Basic | ✅ Multiline YAML (`>`/`\|`) & 1-level `metadata:`, dead/nested `@ref`, absolute paths, placeholders, unified `skill_ops.py doctor` |
| Security preflight | ❌ | ✅ Python AST (distinguishes `str.replace` from `Path.replace`/`os.replace`), shell, JS/TS, HTML/SVG inline & external scripts + `checksums.txt` trust anchor |
| Dependency & fallback kit | ❌ | ✅ `check_environment.py` (`ready` / `partial` / `needs_setup` / `unavailable`) with path-scoped anti-oracle protection |
| Eval design & aggregation | Basic | ✅ `check_eval_design.py` (density, `capability` assertions, discriminating ratio); `aggregate_benchmark.py` (keeps real & explicit `0` tokens, sign-safe deltas, UTF-8) |
| Review viewers | Local HTTP server | ✅ **100% offline static HTML** for both trigger review (`render_trigger_review.py`) and benchmark review (`render_eval_viewer.py`) — zero CDN, no server, XSS-hardened |
| Dependencies | Python + optional extras | ✅ Python 3.9+ **standard library only** |

### Two Practical Highlights

- **A real self-bootstrapped example**: [`examples/env-example-sync/`](examples/env-example-sync/README.md) was built with `skill-engineer` itself to diff `.env` and `.env.example` key names without ever printing secret values. Its eval workspace is honestly labeled as **deterministic fixture replay (not a live LLM run)** — open `eval-workspace/iteration-1/review.html` directly in your browser to see the offline viewer in action.
- **English core, bilingual triggers**: `SKILL.md`, references, scripts, and viewers are in English for open-source contributors, while the frontmatter `description` appends 3 common Chinese trigger phrases (`「做个技能」「检查或优化已有 Skill」「给 Skill 跑评测」`) so Chinese chats trigger reliably too.

---

## 3. How to Use

### Step 1: Install

**Zero-friction options (no manual clone needed)**
- **`skills` CLI**: `npx skills add fossildim/skill-engineer`
- **Portable ZIP (great for ChatGPT & offline setups)**: download `skill-engineer-v2.1.0.zip` and verify `SHA256SUMS.txt` from GitHub Releases (automated via `.github/workflows/release.yml`).
- **Plugin manifest**: `.claude-plugin/plugin.json` and `.claude-plugin/marketplace.json` sit at the repo root.

**From source with `skill_ops.py`** (`install` runs as a **dry-run preview** by default; pass `--apply --install-confirmed --risk-ack "<reason>"` only after checking the plan):

```bash
python3 -B skills/skill-engineer/scripts/skill_ops.py install skills/skill-engineer --platform antigravity
python3 -B skills/skill-engineer/scripts/skill_ops.py install skills/skill-engineer --platform codex
# ChatGPT: export a portable ZIP with `package`, or use `--platform generic --install-root <dir>`
python3 -B skills/skill-engineer/scripts/skill_ops.py install skills/skill-engineer --platform cursor
python3 -B skills/skill-engineer/scripts/skill_ops.py install skills/skill-engineer --platform workbuddy
python3 -B skills/skill-engineer/scripts/skill_ops.py install skills/skill-engineer --platform claude
```

> **Why does `--risk-ack` show up?** `skill_ops.py` contains 7 `shutil.rmtree` / `unlink` calls to clean up temporary staging folders and lock files. `preflight` flags those `file_delete` lines as `high` on purpose so you can verify them before packaging or installing.

### Step 2: Just Describe What You Want

Once installed, you don't need to memorize commands:

- **Create from scratch**: *"Turn my weekly meeting-notes cleanup workflow into a reusable Skill using the Lite tier."*
- **Wrap an existing script**: *"Package this CSV-cleaning Python script as a Standard-tier Skill and run preflight checks."*
- **Audit & fix**: *"Review this existing Skill for gaps, trigger issues, and security risks, then propose a fix list."*
- **Prove it works**: *"Run an A/B behavioral eval comparing v2 vs v1 and render an offline review viewer."*

### Step 3: CLI Quick Reference & Tests

```bash
# Unified health check (validate + checksums + preflight)
python3 -B skills/skill-engineer/scripts/skill_ops.py doctor skills/skill-engineer --text --risk-ack "<review reason>"

# Individual commands
python3 -B skills/skill-engineer/scripts/skill_ops.py validate <skill-dir> [--platform <name>]
python3 -B skills/skill-engineer/scripts/skill_ops.py preflight <skill-dir>
python3 -B skills/skill-engineer/scripts/skill_ops.py checksums <skill-dir> [--write-confirmed]
python3 -B skills/skill-engineer/scripts/skill_ops.py package <skill-dir> --output <out.zip> --write-confirmed

# Trigger review & behavioral eval pipeline
python3 -B skills/skill-engineer/scripts/render_trigger_review.py <queries.json> --output <trigger_review.html> --skill-dir <skill-dir>
python3 -B skills/skill-engineer/scripts/record_timing.py <run-dir> --duration-ms <ms> [--total-tokens <n>]
python3 -B skills/skill-engineer/scripts/check_eval_design.py <iteration-dir> [--discriminating-gap 0.5] --json
python3 -B skills/skill-engineer/scripts/aggregate_benchmark.py <iteration-dir> [--primary <cfg>] [--baseline <cfg>]
python3 -B skills/skill-engineer/scripts/render_eval_viewer.py <iteration-dir> --output <review.html> --benchmark <benchmark.json>

# Run all 21 stdlib unit tests
python3 -B -m unittest discover -s tests -v
```

CI runs across Python `3.9`, `3.11`, and `3.12` on Ubuntu, macOS, and Windows.

---

## 4. Feedback & Next Iterations

Real-world feedback makes this toolkit better — Issues and PRs are warmly welcome:

- **Friction or bugs**: platform path mismatches, overly noisy rules, or missed checks;
- **Trigger misses / false positives**: real prompts that failed to route cleanly;
- **Example Skills**: practical reusable Skills worth showcasing in `examples/`.

See [`CONTRIBUTING.md`](CONTRIBUTING.md) before opening a PR.

### What's Next (and Three Lines I Won't Cross)

Planned ideas: **live multi-model benchmark examples with `review.html` screenshots**, `Lite` & `Full` showcase examples alongside `env-example-sync`, and optional YAML frontmatter list support. Three guardrails stay fixed: **Python 3.9+ standard library only, 100% offline HTML viewers, and a lean `SKILL.md`.**

---

## Acknowledgments

Informal conceptual inspirations rewritten independently in v2.1.0 (kept separate from formal legal licenses below):

- **`skill-writer`** — inspired `SKILL.md` authoring conventions, description phrasing patterns, and task-oriented structure.
- **`skill-crafting`** — inspired multi-gate operation states, five-phase quality/safety reviews, dependency readiness routing, and functional degradation checklists.

## License & Attribution

Licensed under the **Apache License, Version 2.0** — Copyright 2026 **JohnXJohn**. See [`LICENSE`](LICENSE) and [`NOTICE`](NOTICE) for itemized modifications and attribution covering the Apache-2.0 components adapted from Anthropic's [`skill-creator`](https://github.com/anthropics/claude-plugins-official).
