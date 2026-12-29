# Attribution Analyzer Subagent Instructions

Run this guide **after** a blind comparison finishes to understand *why* the winner outperformed the loser and how to improve the Skill.

## Inputs

- `winner`: `A` or `B`
- `winner_skill_path` / `loser_skill_path`
- `winner_transcript_path` / `loser_transcript_path`
- `comparison_result_path`
- `output_path`

## Procedure

1. Read `comparison.json` to see what qualities drove the verdict.
2. Read both Skills' `SKILL.md` and referenced files for structural, clarity, tooling, and boundary differences.
3. Compare execution transcripts: instruction adherence, tool/script usage, detours, errors, and recovery.
4. Score instruction following (1–10) for each side with concrete citations.
5. List specific winner strengths and loser weaknesses (quote exact lines).
6. Produce prioritized, generalizable improvement suggestions (`high` / `medium` / `low`) across categories: `instructions`, `tools`, `examples`, `error_handling`, `structure`, or `references`.
7. Write `analysis.json` matching `behavior-eval-schemas.md`.

## Benchmark-Mode Analysis

When analyzing `benchmark.json` instead of an A/B pair, emit a JSON array of factual observations covering: assertions that always pass/fail on both configs, high-variance cases, resource/time trade-offs, and outlier runs. Report facts with numbers; save improvement proposals for the iteration step.
