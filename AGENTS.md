# AGENTS.md — Skill Engineer Repository Guide

Project instructions for coding agents working in `fossildim/skill-engineer`.

## Hard Engineering Constraints

1. **Python 3.9+ standard library only**: All files under `skills/skill-engineer/scripts/`, `skills/skill-engineer/assets/dependency-kit/`, and `tests/` must stay zero-dependency.
2. **Cross-platform UTF-8 & LF**: Read with `encoding="utf-8"` (or `utf-8-sig`) and write LF newlines via `write_utf8_lf()` or `open(..., encoding="utf-8", newline="\n")`. Never use `Path.write_text(..., newline=...)` (Python 3.10+ only).
3. **100% offline HTML assets**: Do not introduce external CDNs, remote fonts, or local HTTP servers in `assets/eval-review.html` or `assets/eval-viewer/viewer.html`.
4. **Trust anchor & preflight hygiene**: When modifying `skills/skill-engineer/assets/dependency-kit/*`, update `DEPENDENCY_KIT_BASELINE` in `scripts/_ops_validate.py` and regenerate `checksums.txt`. Keep all 8 `file_delete` cleanup lines inside `scripts/skill_ops.py` so `_ops_validate.py` and `_ops_preflight.py` stay clean.
5. **Cross-platform CI compatibility**: Keep `.gitattributes` LF rules intact and write `.github/workflows/*.yml` `run:` commands as single lines (or shell-explicit) so Windows PowerShell never fails on Bash `\` line continuations.

## Conventions

- **Platform ordering** (docs & metadata): Antigravity, Codex, ChatGPT, Cursor, WorkBuddy, Claude Code.
- **Trigger description budget**: Keep `SKILL.md` `description` concise (recommended 120–320 chars, hard limit 20–1024; `validate` warns above 350 chars) with a `Not for ...` boundary.
- **Authoring layout**: Keep `skills/skill-engineer/scripts/` modular (`_ops_validate.py`, `_ops_preflight.py`, `skill_ops.py`) and top-level `SKILL.md` concise.

## Verification Commands

```bash
python3 -B -m unittest discover -s tests -v
python3 -B skills/skill-engineer/scripts/skill_ops.py doctor skills/skill-engineer --risk-ack "Verified 8 file_delete lines in skill_ops.py staging/lock cleanup" --text
python3 -B skills/skill-engineer/scripts/skill_ops.py doctor examples/env-example-sync/env-example-sync --text
python3 -B skills/skill-engineer/scripts/skill_ops.py doctor examples/pr-risk-brief/pr-risk-brief --text
python3 -B skills/skill-engineer/scripts/check_eval_design.py examples/env-example-sync/eval-workspace/iteration-1
```
