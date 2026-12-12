---
name: xp-update
description: Writes knowledge from the current session into .xp/db.jsonl. Use with /xp-update at the end of a session, or when the user explicitly asks for it.
---

# xp-update

Write directly, then show the marker snippet. No exploring. Session knowledge only.

Write only through `python3 ~/.claude/tools/xp.py` (below: `xp.py`), never by hand and never with your own scripts. The tool checks every line; a hook reports anything that bypasses it.

## Prerequisite

`.xp/db.jsonl` must exist. If not, run `/xp-index` first.

## Purpose

The XP database is a semantic floor plan of the codebase. An entry says in 30 seconds what a symbol or rule means in the system, what it connects to, and what the code does not show.

**Each thing lives in one place.** XP says what holds. The to-do says what is open. Measurements belong in logs and git.

## Process

### 1. What goes in?

Every symbol that got an `@xp` marker this session or whose note is outdated, and every rule, trap or decision the code does not show.

| Check | Result |
|-------|--------|
| Already there? (`xp.py search <word>`) | rewrite the existing entry, do not append |
| Note would not go beyond the readable code? | one sentence is enough: role and connections |
| Outdated or irrelevant? | `xp.py delete <id>` |

### 2. Write the note

Fixed form:

1. **Core sentence first:** the statement in at most 160 characters, not starting with a date or stamp word.
2. Connections: dependencies, users, related concepts.
3. If needed `Trap:`, `Decision:`, `Refuted:`.
4. `[[id]]` links at the end. The target must exist.

**Not in it:** measurement histories, case numbers, commit hashes, scratch paths, session diary.

❌ `"Shape is an interface in types.ts"` — syntax, not semantics
❌ `"Refactored Shape today"` — session diary
✅ `"Central canvas data structure, stored in the DB as canvas_object. Consumers: RenderEngine, ExportService. Trap: ShapeNormalizer must run before every render call."`

### 3. Write

```bash
python3 ~/.claude/tools/xp.py xp '{"id": "domain:slug", "keywords": ["search term", "..."], "note": "...", "files": ["src/relevant.ts"]}'
python3 ~/.claude/tools/xp.py xp -   # several JSON lines from stdin, all or nothing
```

Existing ID: only the given fields change. The tool sets `updated`.

| Rule | Limit |
|------|-------|
| Note | 600 characters, 900 with 5 or more incoming links |
| Legacy over the limit | may not get longer |
| Keywords | 3 to 8, lowercase and transliterated (`ue` for `ü`) |

**A rejection means: rewrite, or split sensibly into two entries.** Never bypass the tool, never chop into tiny entries.

`keywords`: terms the way someone would describe the task. Umbrella terms only for plans, otherwise their grep gets expensive.

### 4. Split, merge, new domain

**Split** when the facts can become true independently or someone would plausibly search for only one. **Merge** when one misleads without the other.

Merge: rewrite the target note, then

```bash
python3 ~/.claude/tools/xp.py delete old:id --into target:id
```

The old ID moves into the `alt` field; links and searches for it stay valid. Without `--into` the tool refuses as long as something points at the entry.

A new domain only from 3 entries; until then the closest related one fits.

### 5. Show

Show all new or changed entries (`xp.py search <id>`).

## Markers in code

Three markers, each a comment line directly above the spot. No file header, unless an invariant holds for the whole file.

| Marker | When | Form |
|---|---|---|
| `@xp:<id>` | symbol has an XP entry | `// @xp:auth:token-refresh`, ID identical to the DB |
| `@invariant:<slug>` | real write prohibition | `// @invariant:single-write-path — all DB writes only via source.write()` |
| `@boundary:<slug> <symbol>` | system boundary: IPC, fetch, DB, filesystem | `// @boundary:db-write source.write — batched positions` |

- `@boundary` repeats the symbol name so `grep` finds the spot; the reason goes after the dash.
- Vague markers (`keep-clean`, `handle with care`) and internal function calls: leave out.
- An `@xp` marker without a DB entry is an error: write the entry or delete the marker.

## Read and check

- `xp.py search <words> [--full]`: IDs, keywords, text; transliterates umlauts.
- `xp.py map [domain]`: overview.
- `xp.py check`: dead links, limits, expensive greps, `@xp` markers without an entry, CLAUDE.md hints.
