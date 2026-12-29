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

## 5. Explain *Why* Instead of Shouting MUST

Modern reasoning models generalize better when they understand the failure mode a rule prevents. Replace stacks of all-caps `ALWAYS` / `NEVER` with concise cause-and-effect explanations. Generalize feedback into reusable rules instead of patching for one prompt.

## 6. Size Baseline

| Metric | Healthy Range | Too Light | Too Heavy |
|---|---|---|---|
| `SKILL.md` body lines | 150–450 | Missing gates or examples | Over 500 — split into `references/` |
| Top-level sections | 5–10 | Missing structure | Over 15 — consolidate |
| Actionable snippets | 10–35 | Pure prose | Over 60 — move into references |

## 7. Common Anti-Patterns

- **Too abstract**: essays about good engineering with no executable step.
- **Too narrow**: built for a single one-off task rather than a reusable unit.
- **Grab-bag Skill**: unrelated capabilities bundled together, polluting triggers.
- **Duplicating `--help`**: document non-obvious flag combinations, gotchas, and exit codes instead.
- **Unverified certainty**: clearly mark untested platforms, commands, or estimates as unverified.
