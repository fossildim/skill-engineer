# Trigger Discovery & Regression Testing

Use this workflow during requirement discovery and verification.

## 1. Trigger Phrase Discovery

1. Collect 3–5 authentic user phrasings, including informal wording and abbreviations.
2. Extract natural trigger words instead of internal author jargon.
3. Add implicit requests where the user never names the Skill or domain term.
4. Collect 2–3 near-miss queries that share vocabulary but belong to another task.
5. Fold those signals into `description` (and rerun all cases after every edit).

## 2. Minimal Test Set

- **Positives**: 2–3 realistic user prompts (expand to 8–10 for Full-tier / public releases).
- **Near-miss negatives**: 1–2 closely related non-matching prompts (expand to 8–10 for Full-tier).
- Run every query in a **fresh isolated session** with no shared history and no evaluation framing.

## 3. Recording Format

Track for each query: `ID`, `type` (`positive` / `near-miss`), `prompt`, `expected_trigger`, `actual_trigger`, `summary`, `evidence`, `verdict` (`pass` / `fail` / `not_executed`), `fix`, and `regression_result`.

## 4. Pass Criteria & Baseline Check

- All positives trigger and all near-misses stay quiet → **pass**.
- Missed positive → add realistic phrasing/scenarios to `description` and rerun **all** cases.
- False positive → sharpen scope boundaries and rerun **all** cases.
- If Skill loading cannot be observed in the host, mark as **unverified** (never claim pass).
- Compare one typical task **with** vs **without** the Skill: if outputs are nearly identical, add real procedural/template value or narrow the scope.

## 5. Regression Rule

- Description edits → rerun **every** positive and near-miss query.
- Workflow/safety edits → rerun affected scenarios plus one end-to-end happy path.
- Script edits → rerun normal, boundary, error, and rollback inputs.
- Preserve failed runs in the record; append regression results rather than deleting failure history.
