---
name: update-claude-file
description: Analyzes the current project and rewrites CLAUDE.md radically — precise and light on context. Use with /update-claude-file or when CLAUDE.md is too long, too vague, overloaded, or no longer represents the project.
---

# update-claude-file

Rewrites CLAUDE.md. An agent reading it understands WHAT the project IS, HOW work is done here, and what it must NEVER do.

## Process

### 1. Analysis

```bash
cat CLAUDE.md 2>/dev/null; echo "---"; ls -la; git log --oneline -10 2>/dev/null
```

Also read: package.json / pyproject.toml / go.mod / Cargo.toml, README, CI configs (lint/test/build scripts), `.xp/db.jsonl` if present (decisions, patterns, conventions).

### 2. Derive the categories

For each category: derive from code/config first; note a gap only if nothing reliable is found.

1. **Overview** — what the project is, for whom, in 1-2 sentences.
2. **Summary** — key elements, scope, what the project explicitly is NOT. No prose.
3. **Principles** — how work and decisions are done here. From `.xp/db.jsonl`, commit history, conventions in the code.
4. **Boundaries** — what an agent must NEVER do. Concrete prohibitions (a boundary is a stop sign, a principle is a rule of thumb).
5. **Verification** — build/test/lint commands an agent can use to check a change itself.

### 2b. Assign what exists (only if CLAUDE.md already exists)

New file: skip. Update: assign every paragraph of the old CLAUDE.md a role before rewriting. Move, do not cut.

| Role | Recognize | Target |
|---|---|---|
| Catalog | purpose, scope, prohibitions, check command | stays in CLAUDE.md |
| Factory | rule/decision/trap with reasoning, function and migration details | `/xp-update` |
| Product | states, measurements, phases, dates | log, git, `/todo-update` |
| Contract | multi-step procedure | existing skill (pointer) or new skill |
| Dead | outdated, duplicate, refuted | delete, only after `grep -r` for references |

Before writing, show the assignment as a list (paragraph → role → target). Move only after approval, then write CLAUDE.md.

### 3. One grill session at the end

Ask only about the gaps from step 2 — bundled in one round, not per category. At most 8 questions, one at a time, each with its own recommendation. No gaps left: no questions, write directly.

### 4. Write CLAUDE.md

**Rules:**
- At most 40 lines in total (`xp.py check` warns above that)
- No paths, no file lists
- Every constraint concrete, not abstract
- No point without substance — leave an empty category out instead of writing a placeholder

**Required structure:**

```markdown
# [Project name]

[1-2 sentences: what it is, for whom, what it does.]

## Summary

[Key elements, scope. What it is NOT, if relevant.]

## Principles

- [How work and decisions are done here — rule of thumb]

## Boundaries

- [What an agent must NEVER do — stop sign]

## Verification

[Build/test/lint command(s) that check a change]
```

### 5. Validate before writing

- [ ] Reads completely in 30 seconds
- [ ] No paths, no file lists
- [ ] Boundaries are prohibitions, not principles
- [ ] Verification contains a runnable command, not a placeholder
