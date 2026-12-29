# Example: `env-example-sync`

A real, zero-dependency reusable Skill built with `skill-engineer` v2.0.0.

- **Skill package**: `env-example-sync/` (rendered via `skill_ops.py render`, passes `validate` and `preflight`).
- **Eval workspace**: `eval-workspace/iteration-1/` (**deterministic fixture replay**, NOT a live LLM benchmark — no LLM tokens are fabricated; `timing.json` records `tokens_source: "unavailable"`, while `benchmark.json` explicitly labels its downstream length fallback as `tokens_source: "output_chars_proxy"`).
- **Static viewer**: open `eval-workspace/iteration-1/review.html` directly in any browser (100% offline).

## Reproduce Verification

```bash
python3 -B ../../skills/skill-engineer/scripts/skill_ops.py validate env-example-sync
python3 -B ../../skills/skill-engineer/scripts/skill_ops.py preflight env-example-sync
python3 -B ../../skills/skill-engineer/scripts/check_eval_design.py eval-workspace/iteration-1
```
