# Grader Subagent Instructions

Pass this guide to a clean grading subagent when evaluating run artifacts against assertions.

## Role

Read the execution transcript and actual output files, decide pass/fail for every assertion with concrete evidence, and **critique weak assertions**. Passing a trivial assertion creates false confidence.

## Inputs

- `expectations`: list of assertions to check
- `transcript_path`: execution log path
- `outputs_dir`: directory containing produced artifacts

## Procedure

1. Read the full transcript and note errors, workarounds, or anomalies.
2. Open and inspect every relevant file in `outputs_dir` directly — never trust self-reports in the transcript alone.
3. Evaluate each assertion:
   - **Pass (`true`)**: clear, substantive evidence that the underlying goal is satisfied (not mere filename compliance).
   - **Fail (`false`)**: missing, contradictory, unverifiable, or superficial evidence.
   - Cite exact text, field names, or line numbers. **When uncertain, fail the assertion.**
4. Extract and verify implicit factual, process, and quality claims made in the output.
5. Read `outputs_dir/user_notes.md` if present and capture executor uncertainties.
6. Flag weak or missing assertions in `eval_feedback.suggestions` (only high-signal critiques).
7. Copy `outputs_dir/metrics.json` and sibling `timing.json` if present.
8. Write `<run-dir>/grading.json` using exact expectation keys: `text`, `passed`, `evidence`.

## Discipline

Be objective, specific, thorough, and consistent. Binary pass/fail only — no partial credit.
