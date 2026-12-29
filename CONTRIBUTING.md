# Contributing to Skill Engineer

Thank you for contributing to `skill-engineer`!

## Ground Rules

1. **Zero third-party dependencies**: All scripts in `skills/skill-engineer/scripts/`, `assets/dependency-kit/`, and `tests/` must use the **Python 3.9+ standard library only**.
2. **Cross-platform UTF-8 / LF**: Always pass `encoding="utf-8"` (or `utf-8-sig` on reads) and write LF newlines via `open(..., newline="\n")` (never `Path.write_text(..., newline=...)`, which requires Python 3.10+).
3. **Offline HTML assets**: Never add external CDNs, fonts, or local HTTP servers to `assets/eval-review.html` or `assets/eval-viewer/viewer.html`.
4. **Trust anchor hygiene**: If you edit any file under `skills/skill-engineer/assets/dependency-kit/`, update `DEPENDENCY_KIT_BASELINE` in `scripts/skill_ops.py` and run `skill_ops.py checksums skills/skill-engineer --write-confirmed`.
5. **No hardcoded absolute paths or secrets**: Keep tests and docs clean using `<home>`, `~`, `Path.home()`, and `tempfile`.

## Verification Checklist Before Opening a PR

```bash
python3 -B -m unittest discover -s tests -v
python3 -B skills/skill-engineer/scripts/skill_ops.py validate skills/skill-engineer
python3 -B skills/skill-engineer/scripts/skill_ops.py checksums skills/skill-engineer
python3 -B skills/skill-engineer/scripts/skill_ops.py preflight skills/skill-engineer
```
