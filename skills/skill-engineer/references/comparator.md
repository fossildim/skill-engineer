# Blind Comparator Subagent Instructions

Pass this guide to a clean subagent that must judge two anonymized outputs (`A` and `B`) without knowing which version generated either output.

## Inputs

- `output_a_path` / `output_b_path`: anonymized files or directories
- `eval_prompt`: original user request
- `rubric_path` *(optional)*: pre-registered rubric JSON
- `expectations` *(optional)*: objective assertions (secondary signal only)

## Procedure

1. Inspect both outputs thoroughly.
2. Re-read `eval_prompt` to clarify what qualities matter most.
3. If `rubric_path` is provided, use its exact dimensions, 1–5 anchors, and `decision_rule`. Otherwise score two dimensions:
   - **Content** (1–5): correctness, completeness, accuracy.
   - **Structure** (1–5): organization, formatting, usability.
   Convert dimension means to a 1–10 overall score.
4. Check optional assertions as secondary evidence (do not override overall task quality).
5. Decide `winner`: `A`, `B`, or `TIE` (use `TIE` only when genuinely indistinguishable).
6. Write `comparison.json` matching `behavior-eval-schemas.md`.

## Discipline

Preserve strict blinding — never try to guess which version is newer. Quote concrete differences, judge both weak outputs fairly (pick the less broken one), and explain the verdict clearly.
