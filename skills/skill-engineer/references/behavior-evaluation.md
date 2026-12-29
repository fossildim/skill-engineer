# Behavioral Evaluation (Opt-In Module)

Static checks verify a Skill is well-formed; behavioral evaluation measures whether it **actually improves outputs** using paired configurations, repeated runs, and objective assertions.

## 1. When to Load

Load this module when:

- The user asks whether a Skill genuinely helps, whether a new version is better, or whether it is worth keeping.
- Outputs are objectively verifiable (conversions, diffs, structured extraction, validation, deterministic code).
- Public release or competition evidence requires benchmark data.

Skip binary assertions (use Section 9 instead) for subjective outputs such as creative tone, visual taste, or editorial style.

## 2. Workspace Layout

Keep the eval workspace **outside** the Skill directory as a sibling or dedicated folder:

```text
<skill-name>-workspace/
├── iteration-1/
│   ├── eval-0-descriptive-name/
│   │   ├── eval_metadata.json
│   │   ├── with_skill/
│   │   │   ├── run-1/
│   │   │   │   ├── outputs/
│   │   │   │   ├── grading.json
│   │   │   │   └── timing.json
│   │   │   └── run-2/
│   │   └── without_skill/
│   │       └── run-1/
│   ├── design_report.json
│   ├── benchmark.json
│   ├── benchmark.md
│   ├── review.html
│   └── feedback.json
└── iteration-2/
```

`aggregate_benchmark.py` accepts both numbered `run-*` subdirectories and a single `grading.json` placed directly inside each config directory. Never place `grading.json` directly under `eval-N/` (the aggregator skips it).

## 3. Step 1: Launch Paired Runs Together

Run `with_skill` and baseline in the **same round** so context, timing, and runtime conditions stay comparable:

- **New Skill**: baseline is `without_skill` (same prompt, no Skill path).
- **Upgrading an existing Skill**: baseline is a frozen snapshot of the previous version.

## 4. Step 2: Draft Assertions (Three Classes & Density)

Write objective, descriptive assertions — never generic labels like `check 1`. Classify every assertion under `expectations[].kind`:

| Class | Checks | Role |
|---|---|---|
| `artifact` | File exists, structure/format valid | Baseline gate (often passes on both sides) |
| `content` | Values, logic, redaction, correctness | Separates "done" from "done right" |
| `capability` | Evidence only this Skill produces (exact field names, hashes, tool outputs) | Proves the Skill was actually invoked |

- Aim for **6–8 assertions per case** (single-assertion weight ~12.5%–17%).
- Include at least **1 `capability` assertion** per case.
- Run `check_eval_design.py` after grading: an assertion counts as **discriminating** when the pass-rate gap between configurations is `>= --discriminating-gap` (default `0.5`).
- If the overall discriminating ratio is **< 0.34**, treat aggregate deltas as directional hints only — never proof of value-add.

## 5. Step 3: Multi-Round Runs & Timing Capture

- Use **>= 3 balanced runs per configuration** for variance estimates. If budget allows only 1 run, disclose "single run, no variance data."
- Capture wall-clock timing immediately after each run finishes using `scripts/record_timing.py`:

```bash
python3 -B scripts/record_timing.py <run-dir> --duration-ms 23332 [--total-tokens 84852]
```

Omit `--total-tokens` when unavailable; `record_timing.py` writes `total_tokens: null` and `tokens_source: "unavailable"`. Never disguise character counts as token totals.

## 6. Step 4: Grade, Audit Design, Aggregate & Render Viewer

1. Grade each run into `grading.json` (`text` / `passed` / `evidence` are required exact field names). See `grader.md`.
2. Run design audit:

```bash
python3 -B scripts/check_eval_design.py <iteration-dir> --discriminating-gap 0.5 --json --output <iteration-dir>/design_report.json
```

3. Aggregate results (supports `--primary` / `--baseline` so delta never flips sign alphabetically):

```bash
python3 -B scripts/aggregate_benchmark.py <iteration-dir> --skill-name "<name>" --executor-model "<model>"
```

4. Optionally run an analyst pass (see `analyzer.md`) to surface patterns masked by averages.
5. Render the fully offline static HTML viewer:

```bash
python3 -B scripts/render_eval_viewer.py <iteration-dir> --output <iteration-dir>/review.html --skill-name "<name>" --benchmark <iteration-dir>/benchmark.json
```

Add `--previous-workspace <iteration-prev>` for iteration 2+. **Always let the human inspect the results before modifying the Skill.**

## 7. Step 5: Read Feedback

When the reviewer clicks **Submit All Reviews**, the static page downloads `feedback.json`. Place it in the iteration directory for the next round. Empty notes mean "reviewed, no issue."

## 8. Four Principles for Iterating

1. **Generalize from feedback** — avoid overfitting to the few eval prompts.
2. **Keep instructions concise** — read execution transcripts to spot misleading lines.
3. **Explain *why*** — reasoning beats piles of all-caps rules.
4. **Promote repeated helpers into `scripts/`** — if multiple executors write the same helper script, bundle it once.

## 9. Fallback Path for Subjective Outputs

For writing style, aesthetics, creative tone, or persona outputs:

1. Pre-register **4–6 rubric dimensions** (1–5 scale with observable anchors) in `rubric.json`. Set `"evaluation_mode": "subjective"` and `"rubric": "rubric.json"` in `eval_metadata.json`.
2. Run **blind pairwise** comparison (`A` vs `B`, zero version leaks) using `comparator.md`.
3. Cast **3 independent votes** (`comparison-1.json` … `comparison-3.json`) and take the majority; record `TIE` if split. Report **win rate**, not `pass_rate`.

## 10. Iteration Loop & Stop Conditions

Apply improvements, rerun **all** cases in a fresh `iteration-(N+1)/` directory alongside baseline, render the viewer with `--previous-workspace`, and stop when the user is satisfied, feedback is empty, or gains plateau.

## 11. Optional Blind Comparison & Attribution

When a stricter verdict is needed ("is v2 really better than v1?"), run a blind A/B comparator (`comparator.md` → `comparison.json`) followed by an unblinded attribution pass (`analyzer.md` → `analysis.json`).

## 12. Platform Adaptation

Run each case/round in an isolated session (subagent or clean context). The viewer is 100% static HTML with no local server or external dependencies. Control compute cost by focusing multi-round objective evals on cases that truly distinguish the Skill from baseline.
