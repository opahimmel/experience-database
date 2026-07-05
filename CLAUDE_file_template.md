# CLAUDE.md Setup for the XP Database

What a CLAUDE.md (global or per-project)
needs to contain so an agent actually uses `.xp/db.jsonl` instead of ignoring it.

## Required elements

**1. Precondition**
Only active if `.xp/db.jsonl` exists at the repo root. No reference otherwise —
an agent looking for a file that doesn't exist burns a tool call for nothing.

**2. Keyword lookup before the first file read**
```
grep -i '"<keyword>"' .xp/db.jsonl
```
The quotes around the keyword are required — they force the match onto the
`keywords` array instead of `id` or `note`. Without them, `write` matches any
note containing the word "write", not just entries that carry it as a keyword.

**3. Keyword source**
In this order, first available wins: function/variable name from the request →
error-message string → domain term from the task. If the user describes a
problem instead of naming a code term: derive 2-3 candidate keywords first,
then grep.

**4. Hit count drives the behavior**
- 0 hits → move to the fallback chain (step 5)
- 1-3 hits → homonym check: does the keyword actually match the current
  meaning (e.g. "write" as an IPC call vs. "write" as a logfile)? On a real
  hit, act immediately — no further lookup.
- >3 hits → refine the keyword (more specific term instead of a domain word),
  don't read every hit.

**5. Fallback chain when the DB has no hit**
Marker in code (`@xp:domain:slug` as a comment) → `grep "domain:slug" .xp/db.jsonl`.
Still no hit → read the file directly from context.

**6. Feedback loop**
New non-obvious knowledge surfaced during the session → call `/xp-update`
before the session ends. Expensive paths shouldn't stay expensive.

## Optional: project-specific fallback instead of @xp markers

Projects with their own tagging convention (e.g. `@domain:<area>` instead of
`@xp:slug`) can replace step 5 with that convention — the point is having
*some* targeted file-finding step before the agent greps the whole source tree.


## Optional: paired with boundary checks

Separate from the XP lookup requirement, but often in the same CLAUDE.md:
before writing to a file, `grep "@boundary\|@invariant" <target-file>` to
check what constraints apply. That's a write-time check, not an XP lookup —
don't conflate the two.

## Principle

These rules apply when writing into a new file or response — not as a
checklist run in full on every lookup. A single "does this already exist"
question needs one hit, not a full chain verification.

## Example: a project-level Navigation section

```markdown
## Navigation

Before every lookup: check whether the answer is "already exists".
If so — say that immediately, show how to use it. No further code dive.

**Step 1 — XP database**

Keyword source (in this order, first available wins):
1. Function/variable name from the user request
2. Error-message string, if present
3. Domain term from the task (fallback)

`grep -i "<keyword>" .xp/db.jsonl`

- **No hit** → move to step 2
- **1-3 hits** → check whether a hit answers the *current* question (not just
  a keyword match — homonym check, e.g. "write" as an IPC call vs. "write" as
  a logfile). If yes: act immediately, no further lookup.
- **>3 hits** → refine the keyword (more specific function name instead of a
  domain term) and repeat the grep, instead of reading every hit.

**Step 2 — only if step 1 gives no matching hit**

`grep -rl "@domain:<area>" src/` to find the responsible file.

**Step 3 — only if step 2 gives no hit**

Read the filename directly from context and open the file.

**Feedback loop (after step 2 or 3):**
If this surfaced something not already in step 1 → add an entry to
`.xp/db.jsonl` before the session ends. Expensive paths shouldn't stay expensive.
```
