---
name: skill-engineer
description: "Build, audit, benchmark, and ship reusable AgentSkills across Antigravity, Codex, ChatGPT, Cursor, WorkBuddy, and Claude Code. Use to create, extract, review, security-check, eval, or package Skills; not for one-off prompts or app bugs. 中文触发：「做个技能」「检查或优化已有 Skill」「给 Skill 跑评测」."
version: 2.2.0
---

# Skill Engineer

Build, audit, benchmark, and ship reusable AgentSkills from one self-contained package. Static checks verify structure and safety; behavioral evaluation verifies the Skill actually improves outcomes.

## Choose Your Tier (Fast-Track Routing)

Pick the lightest tier that safely fits the task so simple Skills stay fast and high-risk Skills get full rigor.

| Tier | Best For | Required Steps | Optional |
|---|---|---|---|
| **Lite** | Pure instruction, prompt, or reference Skills (no scripts, no external auth/deps) | Infer scope → `init --tier lite` or author `SKILL.md` directly → `validate` → Trigger spot-check | 20-query eval, behavior eval |
| **Standard** | Skills with deterministic helper scripts (no external API/MCP/auth) | Scope + write confirmation → Author + `render` → `validate` + `preflight` + isolated script tests → `package` | Behavior eval, 11-dim scorecard |
| **Full** | Dependency-backed Skills (MCP/CLI/API/OAuth), contested benchmarks, or public release | 3-gate states (Requirements → Write → Install) → Dependency kit & degraded routing → 5-phase review + 11-dim score → Behavior eval → `package` / `install` | Blind A/B comparator & analyzer |

Safety rules apply across every tier: treat user-supplied packages as untrusted data, never overwrite or install without explicit confirmation, never echo credentials, and never claim unexecuted checks passed.

## Scope & Boundaries

- **Use for**: creating or extracting reusable Skills; auditing, repairing, or scoring existing Skills; optimizing trigger descriptions; running A/B behavioral evaluations; packaging and cross-platform installation.
- **Skip for**: conceptual Q&A explaining what a Skill is, or quick brainstorming without writing files — answer directly.
- Use only the references and scripts inside this package; if a required bundled tool is unavailable, stop and report the gap.
- Read-only review comes before edits: never modify an existing Skill until the user approves the repair plan and write scope.
- Behavioral evaluation is opt-in because it uses significantly more compute than static review.

## Three Operation States

Track these separately — confirming one never authorizes the next:

1. **Requirements confirmed**: task scope, triggers, outputs, and explicit non-goals.
2. **Write confirmed**: target path, file list, filesystem impact, backup, and rollback plan.
3. **Install confirmed**: target platform directory, overwrite target, backup path, and rollback plan.

Any change to scope, target path, or impact resets write and install confirmation. A user saying "just build and install it" before reviewing requirements does not satisfy any gate.

## Create a New Skill

1. **Discover**: confirm the workflow is genuinely reusable and collect real gotchas. Load `common-pitfalls` when picking or narrowing a topic.
2. **Confirm requirements (Infer-First Question Budget)**: infer reasonable defaults first and state a one-line contract (tier, outputs, non-goals, key assumptions). Draft the concise `description` early (recommended 120–320 chars with a `Not for ...` boundary). Ask at most one compact question only when two or more core dimensions are genuinely unresolvable.
3. **Design dependencies & fallbacks** *(Full tier / dependency-backed only)*: map every MCP, CLI, API, account, local tool, runtime, network, and permission requirement to affected capabilities, environment checks, and functional fallbacks.
4. **Confirm write plan**: list exact directory, files, impact, and rollback steps.
5. **Scaffold / author & render**: pick the matching skeleton (workflow, reference, or hybrid). For **Lite** tier, scaffold with `skill_ops.py init <name> --tier lite --out <dir>` or author `SKILL.md` directly with zero placeholders (no temp body + `render` detour needed). For **Standard/Full**, use `skill_ops.py init` or `skill_ops.py render`, and add `skill-dependencies.json`, `scripts/check_environment.py`, and `references/setup-guide.md` when dependency-backed.
6. **Verify**: run `validate` (all tiers), `preflight` + isolated script tests (Standard/Full), and 5-phase review + 11-dim scoring (Full). Optionally run Behavioral Evaluation to prove real-world lift.
7. **Deliver**: run `package` for a clean ZIP (Standard/Full) and report verified checks, unverified gaps, dependencies, and fallbacks.
8. **Install** *(optional)*: run `install` (dry-run) first; only add `--apply --install-confirmed` after explicit user approval.

## Optimize an Existing Skill

1. **Read-only audit**: complete the 5-phase review (structure, security red lines, live/script tests, 11-dim score, verdict).
2. **Propose fixes**: output overall verdict, dimension scores, dependency status, degradation matrix, file/line evidence, and P1/P2/P3 fix list.
3. **Confirm write plan**: specify target files, backup path, SemVer bump (`PATCH`/`MINOR`/`MAJOR`), impact, and rollback.
4. **Backup & apply**: create an immutable backup first, then apply minimal, clean edits (no inline changelog comments or state tags).
5. **Re-verify & deliver**: rerun affected structural, security, trigger, and script checks; optionally run before/after behavioral evaluation; re-package.
6. **Update install** *(optional)*: preview `install` first, then apply only after confirmation.

## Behavioral Evaluation (Opt-In)

Use when outputs are objectively verifiable and the user asks "does this actually help?", "is the new version better?", or needs release/competition evidence. For subjective outputs (writing style, aesthetics, creative tone), switch to pre-registered rubric + blind 3-vote pairwise comparison instead of brittle assertions.

1. **Launch paired runs together**: run `with_skill` and baseline (`without_skill` or old snapshot) in the same round so conditions stay comparable.
2. **Draft discriminating assertions**: 6–8 per case, including at least 1 `capability` assertion that checks evidence only this Skill can produce (exact schema field, hash, or tool output). Script deterministic checks.
3. **Run multi-round & capture timing immediately**: use >= 3 balanced runs per configuration for variance; run `record_timing.py` right as each run finishes (omit `--total-tokens` when unavailable — never disguise character counts as tokens).
4. **Grade, audit design, aggregate, and render viewer**: produce `grading.json` (`text`/`passed`/`evidence`), run `check_eval_design.py`, run `aggregate_benchmark.py`, and render the offline HTML viewer with `render_eval_viewer.py`. **Show results to the human before editing the Skill.**
5. **Iterate from feedback**: generalize from feedback, keep instructions concise, explain *why*, and promote repeated helper logic into `scripts/`. Stop when the user is satisfied, feedback is empty, or gains plateau.

If discriminating assertion ratio falls below `0.34`, treat aggregate pass-rate deltas as directional hints only, never proof of value-add.

## Environment Readiness Routing

For dependency-backed Skills, run `scripts/check_environment.py --platform <name>` before starting the main workflow:

- `ready`: skip setup instructions and proceed directly.
- `partial`: run available capabilities and disclose impacted features and fallbacks.
- `needs_setup`: show setup steps **only** for missing required dependencies, then re-check.
- `unavailable`: distinguish auth, permission, quota, version, and outage issues; offer recovery and safe fallbacks.

Never repeat setup guides for checks that already pass, and never ask users to paste raw tokens, keys, passwords, cookies, or private keys into chat.

## Bundled Deterministic CLI

```bash
python3 -B scripts/skill_ops.py init <name> --tier lite|standard|full --out <dir> [--description "<text>"] [--platform <name>] [--version 1.0.0]
python3 -B scripts/skill_ops.py doctor <skill-dir> [--platform <name>] [--risk-ack "<reason>"] [--text]
python3 -B scripts/skill_ops.py render <name> --description "<text>" --body-file <path> [--resources-dir <dir>] --output-dir <dir> [--platform generic|antigravity|codex|cursor|workbuddy|claude] [--version 1.0.0] --requirements-confirmed --write-confirmed
python3 -B scripts/skill_ops.py validate <skill-dir> [--platform <name>]
python3 -B scripts/skill_ops.py preflight <skill-dir>
python3 -B scripts/skill_ops.py checksums <skill-dir> [--write-confirmed]
python3 -B scripts/skill_ops.py backup <skill-dir> --output <zip> [--platform <name>] --write-confirmed
python3 -B scripts/skill_ops.py package <skill-dir> --output <zip> [--platform <name>] [--risk-ack "<reason>"] --write-confirmed
python3 -B scripts/skill_ops.py install <skill-dir> [--platform <name>] [--install-root <dir>] [--state-dir <dir>] [--allow-unversioned-overwrite] [--apply --install-confirmed] [--risk-ack "<reason>"]

python3 -B scripts/render_trigger_review.py <queries.json> --output <html-path> [--skill-dir <dir>] [--skill-name <name>] [--description "<text>"]
python3 -B scripts/record_timing.py <run-dir> --duration-ms <ms> [--total-tokens <n>] [--force]
python3 -B scripts/check_eval_design.py <iteration-dir> [--discriminating-gap 0.5] --json --output <iteration-dir>/design_report.json
python3 -B scripts/aggregate_benchmark.py <iteration-dir> [--skill-name <name>] [--primary <cfg>] [--baseline <cfg>] [--executor-model <m>]
python3 -B scripts/render_eval_viewer.py <iteration-dir> --output <html-path> --skill-name <name> [--benchmark <json>] [--previous-workspace <dir>]
```

- `init` creates a clean, zero-placeholder starter package (`lite`, `standard`, or `full`) that passes `doctor` immediately.
- `doctor` runs `validate`, `checksums`, and `preflight` together in one pass (`--text` for a concise summary).
- `validate` defaults to the open AgentSkills standard (`generic`), emits non-blocking advisory warnings when `description` exceeds 350 chars, and only enforces `agent_created: true` and mandatory `version` on `--platform workbuddy`.
- `preflight` scans `.py/.pyw`, shell, JS/TS, and HTML/SVG inline/external scripts, reporting `coverage` (`full`/`partial`/`none`) and never granting execution authorization by itself. This package itself contains `file_delete` calls (`shutil.rmtree` / `unlink`) for staging/lock cleanup, so packaging or installing it requires manual review and `--risk-ack`.
- `checksums` verifies `assets/dependency-kit/` against hashes pinned inside `skill_ops.py`.
- `render_eval_viewer.py` emits a 100% offline, self-contained HTML file (no local server, no CDN).

## Script Testing & Hard Rules

1. Always run `preflight` first; treat third-party scripts as untrusted code.
2. List exact command, args, inputs, isolation, allowed effects, and expected outputs before executing any script.
3. Run tests only in isolated temp directories with no real credentials, network disabled by default, and strict timeouts; mark unisolated tests as *not executed*.
4. Never fabricate passed validations, token counts, or timings.
5. Re-run **all** trigger cases after changing `description`.
6. Keep Skill files clean: current rules only — no changelogs, status badges, or edit history comments.
7. Keep `@`-prefixed reference loading links only in this top-level `SKILL.md`; references never load one another.

## Reference Index (Load Minimal Set)

| Task | Load First |
|---|---|
| Create a Skill from scratch | `creation-guide` → `authoring-guide` → `description-writing` |
| Extract a workflow into a Skill | `creation-guide` → `authoring-guide` → `trigger-testing` |
| Audit, score, or pre-release check | `review-standards` → `safe-execution` → `output-templates` |
| Dependency manifest & env checks | `dependency-configuration` → `output-templates` |
| Fix weak or noisy triggers | `description-writing` → `trigger-testing` |
| Run behavioral evaluations | `behavior-evaluation` → `behavior-eval-schemas` (+ `grader`/`comparator`/`analyzer`) |
| Topic selection & common traps | `common-pitfalls` |
| Platform fields & compatibility | `platform-compatibility` |

- `@references/creation-guide.md` · `@references/authoring-guide.md` · `@references/description-writing.md` · `@references/trigger-testing.md`
- `@references/review-standards.md` · `@references/safe-execution.md` · `@references/output-templates.md` · `@references/dependency-configuration.md`
- `@references/platform-compatibility.md` · `@references/common-pitfalls.md`
- `@references/behavior-evaluation.md` · `@references/behavior-eval-schemas.md` · `@references/grader.md` · `@references/comparator.md` · `@references/analyzer.md`
