# Contributing to Skill Engineer

Thank you for contributing to `skill-engineer`!

## Ground Rules

1. **Zero third-party dependencies**: All scripts in `skills/skill-engineer/scripts/`, `assets/dependency-kit/`, and `tests/` must use the **Python 3.9+ standard library only**.
2. **Cross-platform UTF-8 / LF**: Always pass `encoding="utf-8"` (or `utf-8-sig` on reads) and write LF newlines via `open(..., newline="\n")` (never `Path.write_text(..., newline=...)`, which requires Python 3.10+).
3. **Offline HTML assets**: Never add external CDNs, fonts, or local HTTP servers to `assets/eval-review.html` or `assets/eval-viewer/viewer.html`.
4. **Trust anchor hygiene**: If you edit any file under `skills/skill-engineer/assets/dependency-kit/`, update `DEPENDENCY_KIT_BASELINE` in `scripts/_ops_validate.py` and run `skill_ops.py checksums skills/skill-engineer --write-confirmed`.
5. **No hardcoded absolute paths or secrets**: Keep tests and docs clean using `<home>`, `~`, `Path.home()`, and `tempfile`.
6. **Modular CLI boundaries**: Validation and frontmatter parsing live in `scripts/_ops_validate.py`, static security preflight lives in `scripts/_ops_preflight.py`, and CLI commands plus staging cleanup live in `scripts/skill_ops.py`.

## Verification Checklist Before Opening a PR

Run the same unified checks enforced by `.github/workflows/ci.yml`:

```bash
python3 -B -m unittest discover -s tests -v
python3 -B skills/skill-engineer/scripts/skill_ops.py doctor skills/skill-engineer --risk-ack "Verified 8 file_delete lines in skill_ops.py staging/lock cleanup" --text
python3 -B skills/skill-engineer/scripts/skill_ops.py doctor examples/env-example-sync/env-example-sync --text
python3 -B skills/skill-engineer/scripts/skill_ops.py doctor examples/pr-risk-brief/pr-risk-brief --text
python3 -B skills/skill-engineer/scripts/check_eval_design.py examples/env-example-sync/eval-workspace/iteration-1
```
