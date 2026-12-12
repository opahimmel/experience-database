---
name: todo-update
description: Creates to-dos, changes their text or status, or closes them in .xp/todo.jsonl. Use with /todo-update when a new task comes up, a task is started or finished, or the user asks for open tasks.
---

# todo-update

Write directly, then show the changed line. No exploring.

Write only through `python3 ~/.claude/tools/xp.py` (below: `xp.py`), never by hand and never with your own scripts.

**Each thing lives in one place.** The to-do says what is open. XP says what holds. Measurements belong in logs and git.

## Prerequisite

`.xp/todo.jsonl` must exist. If not, run `/todo-index` first.

## Four cases

### 1. Create a task

First check whether it exists: `xp.py search --todo <word>`. On a hit: no duplicate, report its status instead.

```bash
xp.py todo '{"id": "domain:slug", "task": "...", "keywords": ["...", "..."], "xp_ref": null}'
```

- `task`, fixed form: problem, what to do, `Done when:`. At most 450 characters, 900 with keyword `done-criterion`. The first sentence says in at most 160 characters what it is about.
- `id`: `domain:slug`, domain from the project area.
- `keywords`: 2 to 5, lowercase. Plan tags like `stage`, `q1`, `x-plan`, `done-criterion` do not count.
- `schicht` (layer): own field instead of a keyword, where the project tracks layers.
- `xp_ref`: XP ID, alt value or XP keyword, otherwise `null`.

### 2. Change the text

The state is replaced, not appended. The tool rejects pure appending.

```bash
xp.py todo '{"id": "domain:slug", "task": "new state"}'
```

Legacy text over the limit may be corrected, but not get longer.

### 3. Change the status

```bash
xp.py status domain:slug in_progress
```

Open is everything except `done` and `ersetzt`: `pending`, `in_progress` (at most 2 at a time), `nach-bedarf`, project-specific ones like `tested`. The tool rejects other statuses as typos.

### 4. Close

A finished to-do is deleted, not left standing: finished lines clutter the search.

1. Knowledge that still holds goes into XP with `/xp-update`, especially decisions and client answers with a date. What git or a log already keeps (measurement, commit) needs no entry.
2. If the ID is mentioned anywhere (code, docs, XP, other to-dos: `grep -rn "<id>" --exclude-dir=.git .`), it goes as `alt` onto the matching XP entry. That way `xp.py search <id>` still finds it.
3. Delete: `xp.py delete domain:slug --todo`. If an `ersetzt` to-do points at it, that one is done too: delete it first.

Superseded, but the successor is still open:

```bash
xp.py status domain:slug ersetzt --by other:id
```

## Rules

- Delete on closing (case 4) or a wrong entry: `xp.py delete domain:slug --todo`. The tool refuses as long as something points at it.
- No `priority` field, no subprojects, no `assignee` — solo operation.
- One task = one entry. Split compound tasks when the parts can finish independently.

## Show

After every change show the line (`xp.py search <id>`). For "what is open": `xp.py open` (with `--all` also `nach-bedarf`).
