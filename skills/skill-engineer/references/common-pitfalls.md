# Common Pitfalls & Topic Selection

Consult this guide when choosing a Skill topic, debugging weak triggers, or designing evaluations.

## Authoring Pitfalls

1. **Writing `description` as a feature blurb**: include what it does, when to use it, key capabilities, and authentic user phrases.
2. **Being overly shy in triggers**: agents default to under-triggering; name concrete situations including implicit requests where the user omits jargon.
3. **Turning `SKILL.md` into a wall of prose**: stay under 500 lines and move depth into `references/`.
4. **Repeating basics the model already knows**: focus on gotchas, team conventions, failure modes, and fixed templates.
5. **Overlapping trigger surfaces**: keep one focused job per Skill so unrelated Skills do not collide.
6. **Using placeholders or `foo`/`bar` examples**: provide realistic, copyable outputs.
7. **Making the agent improvise deterministic work**: push repeatable parsing, diffing, and validation into `scripts/`.
8. **Omitting pass/fail criteria and output templates**: give concrete examples and checkable completion rules.
9. **Package hygiene mismatches**: directory name must match `name`, `SKILL.md` casing must be exact, and `@`-prefixed loading links stay top-level.
10. **Packaging a single one-off task**: generalize to a reusable unit rather than one specific ticket.
11. **Bundling unrelated abilities**: grab-bag Skills dilute trigger precision.
12. **Tripping your own `absolute_path` rule in test fixtures**: use neutral placeholders (`<home>`, `~`, `Path.home()`, `tempfile`) instead of literal user/system paths inside Skill files.

## Evaluation Pitfalls

1. **Weak assertions**: checking only "file exists" lets broken outputs pass. Verify content and Skill-specific evidence.
2. **Trivial negative queries**: test near-miss prompts with shared vocabulary and different intent.
3. **Running baseline in a separate round**: always launch `with_skill` and baseline together.
4. **Overfitting `description` to training queries**: decide the winner on held-out queries.
5. **Forcing binary assertions onto subjective work**: use pre-registered rubrics and blind 3-vote pairwise reviews for writing style or aesthetics.
6. **Manually eyeballing scriptable checks**: automate repeatable assertions.
7. **Ignoring repeated helper scripts across runs**: if every eval executor writes the same helper script, promote it into `scripts/`.
8. **Drawing conclusions from a single run**: use >= 3 balanced runs when claiming stability or variance.

## Topic Selection

**Good candidates**: deterministic correctness (validators, converters, formatters), narrow deep workflows, high-frequency habits with non-obvious gotchas, and objectively testable tasks.

**Avoid**: generic persona roleplay, generic "writing assistant" Skills, grab-bag collections, unverifiable external-system demos, or anything requiring credential abuse or rule bypasses.

## Required Pre-Release Checks

Verify positive triggers, near-miss restraint, long-context adherence, cross-platform/encoding behavior, script edge/error/rollback paths, baseline lift, and full trigger regression after any `description` edit.
