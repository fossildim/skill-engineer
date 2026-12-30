# Writing Trigger Descriptions

`description` is the only part of a Skill always visible to the agent before activation. If it fails to match, the best `SKILL.md` body in the world never loads.

## 1. The Four Required Elements

| Element | Question Answered |
|---|---|
| **What it does** | One crisp sentence stating the core job |
| **When to use it** | 2–4 concrete scenarios or situations |
| **Key capabilities** | Specific artifacts, checks, or guarantees delivered |
| **Trigger phrases** | Words users actually type (including casual phrasing) |

## 2. Template & Contrast

```text
[What it does]. [When to use it: 2–4 scenarios]. [Key capabilities]. [2–3 realistic trigger phrases].
```

Strong example:

```yaml
description: "Scan a user-specified downloads folder, generate a categorized move preview, and move files only after confirmation. Use when organizing downloads, archiving files by type, cleaning cluttered folders, or previewing a sorting plan. Supports conflict handling, hidden-file boundaries, and rollback manifests."
```

Weak example:

```yaml
description: "A skill for managing files."
```

If your Skill serves multilingual users (for example, an English open-source Skill also used in Chinese workflows), keep the core English description crisp and optionally append 2–3 short target-language trigger phrases at the end.

## 3. Length, Startup Budget & Negative Boundaries

- **Hard limit**: **20–1024 characters**.
- **Recommended budget**: **120–320 characters**. Installed Skill descriptions remain loaded in startup context across every session, so `skill_ops.py validate` emits an advisory warning above **350 characters**.
- **Front-load the core job** in the first 150–200 characters, since compact previews truncate tails.
- **Add a short negative boundary** (`Not for ...` / `not for ...`) to suppress false triggers on adjacent requests that share keywords.

## 4. Counteracting Under-Triggering

Agents tend to under-trigger and try handling tasks directly with generic tools. Counter this with concrete scenarios — including "even if the user doesn't name the Skill or jargon" — rather than empty imperatives like "ALWAYS use this Skill."

## 5. Building a 20-Query Trigger Eval Set

Write 8–10 **positive** queries (formal, casual, implicit, competing-tool cases) and 8–10 **near-miss negatives** (shared keywords, different intent).

- Bad negative for a file-organizer Skill: `"Write a poem"` (proves nothing).
- Good negative: `"Download a PDF reader"` or `"How do I improve my file management habits?"` (tests real boundaries).

Render the offline review page with `scripts/render_trigger_review.py` so a human can edit queries and export `eval_set.json`:

```bash
python3 -B scripts/render_trigger_review.py queries.json --output trigger_review.html --skill-dir <skill-dir>
```

Test each exported query in an isolated session, and always evaluate the **final** description on held-out queries to avoid overfitting.
