# Authoring Guide

This guide explains how to write `SKILL.md` prose so an AI agent reliably follows it on real user requests.

## 1. Pick the Skeleton That Fits

| Type | Typical Domain | Structure Focus |
|---|---|---|
| **Workflow** | Reviews, releases, migrations, multi-step ops | Numbered steps, gates, inputs/outputs, failure branches |
| **Reference** | CLI tools, libraries, format specs, troubleshooting | Task-oriented sections, copyable snippets, quick index |
| **Hybrid** | Tool-backed workflows (e.g., `skill-engineer`) | Workflow outer shell with reference snippets inside steps |

Ask one question: does the user come here to *follow a procedure* or *look up how to do something*?

## 2. "When to Use" Section

Place a short bullet list right after the title summarizing 4–8 concrete scenarios using action verbs ("Audit...", "Convert...", "Sync..."). Do not repeat `description` verbatim: `description` handles triggering, while this section confirms the agent picked the right Skill.

## 3. Organize by Task, Not by Theory

Group headings around jobs the user brings, not abstract concepts. If a prose paragraph runs past 10 lines with no command, schema, flag, or decision rule, tighten it into an actionable rule or table.

## 4. Examples & Copyable Snippets

- Label code blocks with their language (`bash`, `python`, `json`, `yaml`).
- Use realistic names and values instead of `foo`/`bar`.
- Show both a template and a filled-in example whenever a Skill demands a structured output.
- Verify commands before documenting them (e.g., `python3` vs `python`, `docker compose` vs `docker-compose`).

## 5. Modern Skill Patterns

High-performing reusable Skills share four lightweight patterns:

- **Outcome Contract + Definition of Done**: open with 4 crisp lines (`Outcome`, `Done when`, `Evidence`, `Not for`) so the agent knows what proves completion before calling tools.
- **Infer-First Question Budget**: infer sensible defaults from context and state a one-line plan up front. Ask at most one compact question (up to 2 parts) only when two or more critical choices are genuinely unresolvable.
- **Failure-Driven Gotchas Table**: replace paragraphs of abstract advice with a compact `| Symptom | Rule |` table capturing concrete traps you have actually hit.
- **Context Budget Tiering**: keep the default execution path summary-level and pull heavy checklists, schemas, or deep diagnostics from `references/` only when triggered.

## 6. Explain *Why* Instead of Shouting MUST

Modern reasoning models generalize better when they understand the failure mode a rule prevents. Replace stacks of all-caps `ALWAYS` / `NEVER` with concise cause-and-effect explanations. Generalize feedback into reusable rules instead of patching for one prompt.

## 7. Tiered Size Baseline

| Tier | `SKILL.md` Body Lines | Top-Level Sections | Notes |
|---|---|---|---|
| **Lite** | 40–120 | 4–7 | Pure instructions/refs; concise beats padded |
| **Standard** | 100–250 | 5–9 | Helper script(s) + focused checklist/reference |
| **Full** | 150–450 | 6–10 | Multi-gate / dependency-backed; hard cap 500 |

## 8. Common Anti-Patterns

- **Too abstract**: essays about good engineering with no executable step.
- **Too narrow**: built for a single one-off task rather than a reusable unit.
- **Grab-bag Skill**: unrelated capabilities bundled together, polluting triggers.
- **Duplicating `--help`**: document non-obvious flag combinations, gotchas, and exit codes instead.
- **Unverified certainty**: clearly mark untested platforms, commands, or estimates as unverified.
