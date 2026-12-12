---
name: todo-index
description: Sets up the to-do database (.xp/todo.jsonl) — greppable like the XP system, optionally linked to .xp/db.jsonl via xp_ref. Use with /todo-index, or when a repo has no .xp/todo.jsonl yet.
---

# todo-index

Setup for the to-do database. One run; after that everything goes through `/todo-update`.

## Check the prerequisite

```bash
ls .xp/todo.jsonl 2>/dev/null
```

Exists → do nothing, point to `/todo-update`. Does not exist → setup.

## Setup (once)

```bash
mkdir -p .xp && touch .xp/todo.jsonl
```

Empty file, no example entry. Check whether `~/.claude/CLAUDE.md` already has a `### To-dos` section (`grep -q "### To-dos" ~/.claude/CLAUDE.md`). If not, append:

```markdown
### To-dos

If `.xp/todo.jsonl` exists in the repo root:

**Before every new task**: `python3 ~/.claude/tools/xp.py search --todo <word>` — is it already running? Do not create it twice.

**Show open tasks**: `python3 ~/.claude/tools/xp.py open`. No full read of the file.

**Change or close a task**: never edit the line by hand — run `/todo-update`.

New task noticed (the user names it, or it comes up while working) → run `/todo-update`, do not silently forget it.
```

## Format (reference for /todo-update)

```json
{"id": "domain:slug", "status": "pending", "task": "Short description", "keywords": ["search", "terms"], "xp_ref": null, "created": "YYYY-MM-DD", "done": null}
```

- `status`: open `pending`, `in_progress`, `nach-bedarf` (on demand); closed `done`, `ersetzt` (superseded, needs `ersetzt_durch`). The status and field names are German for historical reasons; the tool expects them as written.
- `xp_ref`: optional, an ID or keyword in `.xp/db.jsonl` when the task builds on an existing XP concept.
- No `priority` field: order follows the file. Ask which one comes first when it matters.
