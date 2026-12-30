---
name: pr-risk-brief
description: "Produce a short pre-merge risk brief from a git diff or PR summary, highlighting breaking changes, migrations, security exposure, and missing tests. Use before merging or requesting review; not for line-by-line style review or writing fixes."
version: 1.0.0
---

# PR Risk Brief

## Outcome Contract

- **Outcome**: A concise one-screen risk brief covering blast radius, regression risk, missing verification, and merge readiness.
- **Done when**: Every risk cites a concrete changed file/hunk and ends with a single verdict (`Safe to merge`, `Merge after checks`, or `Hold`).
- **Evidence**: Read-only diff output, changed file paths, and test/CI results supplied or inspected in this session.
- **Not for**: Style nitpicks, full line-by-line code reviews, or editing code without explicit approval.

## Question Budget

Infer the base branch and scope from the provided PR or `git diff` first, and state a one-line assumption (for example, diffing `HEAD` against `main`). Ask at most one compact question only when no diff, PR description, or target branch can be identified.

## Workflow

1. **Collect read-only diff evidence**: inspect changed files (`git diff --stat`) and full hunks for high-impact areas (auth, schema/migrations, config, CI, dependency manifests, deletion logic).
2. **Classify risks** across four checks:
   - **Breaking behavior**: public API, CLI flags, config keys, or data format changes.
   - **Data & security**: credential handling, permissions, file deletion, network egress, or untrusted input parsing.
   - **Rollout & rollback**: irreversible migrations, missing feature flags, or cross-OS incompatibilities.
   - **Verification gaps**: changed behavior lacking tests or untested platforms.
3. **Emit the brief** with at most 5 risk bullets ordered highest-severity first:
   - Format: `[severity] <risk> (<file>:<line>) -> <concrete check or mitigation>`.
   - End with one verdict line and any uninspected gaps.

## Gotchas

| Symptom | Rule |
|---|---|
| Large generated lockfile or snapshot hides real edits | Separate generated files in the summary and inspect hand-written logic first |
| Assuming CI passed because tests exist | Only report checks actually run or quoted in this session |
| Mixing style feedback into risk review | Omit formatting nits unless they change runtime behavior |
| Reviewing beyond the diff | Flag pre-existing issues separately as out of scope |

## Verification

- [ ] Every risk references real diff evidence (`file:line` or hunk).
- [ ] No files were modified (read-only analysis).
- [ ] One clear merge verdict and explicit unverified gaps are included.
