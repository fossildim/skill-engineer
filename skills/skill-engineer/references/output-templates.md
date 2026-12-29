# Standard Output Templates

Use these templates across creation, review, testing, and delivery so status, evidence, and uncovered gaps stay explicit.

## Requirements Confirmation Card

```markdown
## Requirements Confirmation
- Status: Pending confirmation
- Core job: <single clear task>
- Target user: <who uses this>
- Realistic user prompts: <3-5 authentic phrasings>
- Inputs: <provided content / accessible data>
- Outputs & acceptance criteria: <format + pass/fail rule>
- Never do: <explicit boundaries and prohibited actions>
- Planned files: <SKILL.md, scripts/, references/, assets/>
- Output directory: <relative or placeholder path>
- Open questions: <only decisions blocking next step>

Confirming requirements does not authorize writing files or installing.
```

## Write Plan Card

```markdown
## Write Plan
- Status: Pending confirmation
- Target directory: <destination path>
- Create: <files>
- Modify: <files>
- Overwrite / move: <files or "None">
- Filesystem impact: <summary>
- Backup: <backup path and verification, or "N/A (new Skill)">
- Rollback: <exact recovery steps>

Confirming this write plan does not authorize installation.
```

## Dependency & Setup Guide Summary

```markdown
| Dependency | Type | Required | Capabilities | Env Check | Official Setup URL | Storage | Fallback |
|---|---|---|---|---|---|---|---|
| <name> | mcp/cli/api/account/runtime/permission | yes/no | <list> | <check> | <https://...> | <env/keychain> | <fallback + limits> |
```

For each dependency requiring setup or auth, list: purpose, supported versions, official homepage/docs/download URLs, login URL, credential console path, minimum scopes, step-by-step setup, safe storage, minimal read-only verify command, expiry/quota handling, rotation/revocation path, and verification date (`YYYY-MM-DD`).

## Environment Check Result

```markdown
## Environment Check
- Overall status: ready / partial / needs_setup / unavailable
- Platform: <generic/claude/cursor/codex/antigravity/workbuddy>
- Requested capabilities: <list>
- Passed: <names/versions only — never credential values>
- Missing required: <dep + setup link>
- Missing optional: <dep + impacted features + fallback>
- Faults: <auth / permission / quota / version / network / service>
- Next action: Proceed / Setup & re-check / Proceed degraded / Stop
```

## Functional Degradation Matrix

```markdown
| Capability | Trigger | Fallback | User Input | Limitations & Label | Recovery | Stop Condition |
|---|---|---|---|---|---|---|
| <cap> | <condition> | <safe alt> | <minimal> | <gaps + verified/partial/inferred/unverified> | <steps> | <when to halt> |
```

## Trigger & Script Test Records

```markdown
| ID | Type | User Prompt | Expected | Actual | Summary | Evidence | Verdict | Regression |
|---|---|---|---|---|---|---|---|---|
| T01 | positive | "<prompt>" | yes | yes | <summary> | <session> | pass | none |
| T02 | near-miss | "<prompt>" | no | no | <summary> | <session> | pass | none |
```

For scripts, record: relative path & SHA-256, origin & trust level, capability inventory, exact command & args, test inputs (normal/edge/error), isolation setup, expected vs actual output & exit code, file/network changes, verdict (`pass`/`fail`/`not_executed`/`blocked`), and regression notes.

## 11-Dimension Scorecard & Fix List

```markdown
| # | Dimension | Score / N/A | Evidence 1 | Evidence 2 | Rationale | Fix (<8) |
|---|---|---:|---|---|---|---|
| 1-11 | <dimension> | 1-10 or N/A | <direct evidence> | <direct evidence> | <why> | <action> |
```

Compute average across applicable dimensions to 1 decimal place (`N/A` excluded from both numerator and denominator).

```markdown
| ID | Priority | Issue | Evidence | Impact | Location | Fix | Verify | Status |
|---|---|---|---|---|---|---|---|---|
| F01 | P1/P2/P3 | <fact> | <file:line / output> | <impact> | <path> | <action> | <test> | open/fixed/deferred |
```

## Delivery Summary & Behavioral Eval Summary

```markdown
## Delivery Summary
- Artifacts: <directory and/or ZIP>
- Version & platform: <version / platform>
- Verified: <actually executed checks>
- Not verified: <unexecuted items + reason>
- Out of scope: <boundaries>
- Install status: not installed / previewed / installed
- Backup & rollback: <path + steps>
- Try asking: <2-3 realistic user prompts>
```

```markdown
## Behavioral Eval Conclusion
- Workspace: <iteration directory>
- Cases & runs: <N cases × R balanced runs>
- Configs: <primary vs baseline>
- Design check: high <h> / medium <m> / low <l>; discriminating ratio <r>
- Pass rate: primary <mean ± sd> / baseline <mean ± sd> / delta <±x>
- Time: <mean ± sd, note whether measured or unavailable>
- Tokens: <mean ± sd, note tokens_source: provider / output_chars_proxy / unavailable>
- Discriminating assertions: <list>
- Non-discriminating assertions: <list>
- Human review notes: <summary>
- Conclusion: measurable lift / inconclusive / negative delta
- Next iteration: <planned changes>
```
