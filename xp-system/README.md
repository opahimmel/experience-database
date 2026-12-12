# XP-System

Agents re-read the same codebase over and over — which relationships hold, which
traps exist, where to begin. The XP-System makes non-obvious insights and open
tasks greppable, so an agent looks things up on demand instead of loading everything.

## Layers

| Layer | Where | What |
|---|---|---|
| Database | `.xp/db.jsonl` | One line per insight, found by keyword |
| To-dos | `.xp/todo.jsonl` | One line per task, optionally linked to an insight |
| Markers | `@xp:<id>` in code | Points from a code block to its entry |
| Write path | `bin/xp.py` | The only way to write `.xp/`: validates every line |
| Hook | `hooks/hooks.json` | Flags hand edits to `.xp/` after every tool call |

## Installation

```
/plugin marketplace add opahimmel/experience-database
/plugin install xp-system@experience-database
```

On session start the plugin links `~/.claude/tools/xp.py` to its own copy,
unless a real file already sits there. Skills and docs call it by that path.

Then add the navigation section to `~/.claude/CLAUDE.md`: without it, agents
don't know the database exists. `/xp-index` writes a starter section; the full
protocol is in [`../CLAUDE_file_template.md`](../CLAUDE_file_template.md).

## Skills

| Skill | When |
|---|---|
| `/xp-index` | Once per repo: creates `.xp/db.jsonl`, indexes the codebase in a fast first pass |
| `/xp-update` | End of session: writes new insights, places markers |
| `/todo-index` | Once per repo: creates `.xp/todo.jsonl` |
| `/todo-update` | A task appears, starts or ends |
| `/update-claude-file` | Rewrites a project's CLAUDE.md, short and precise |

## Commands

`python3 ~/.claude/tools/xp.py <command>`

| Command | Does |
|---|---|
| `xp '<json>'` / `todo '<json>'` | Write or update one entry (`-` reads stdin) |
| `status <id> <status> [--text T] [--by ID] [--date YYYY-MM-DD]` | Change a to-do's status |
| `delete <id> [--into TARGET] [--xp\|--todo]` | Delete, or merge an insight into another (old ID becomes `alt`) |
| `search <words> [--full] [--xp\|--todo]` | Search IDs, keywords and text; umlauts folded |
| `map [domain] [--all]` | Overview by domain |
| `open [--all]` | Open to-dos, `in_progress` first |
| `check [--changed]` | Validate both files and all `@xp` markers |
| `hook` | PostToolUse entry point |
| `--selftest` | Runs the built-in tests |

German aliases work too: `such`, `karte`, `offen`, `pruefe`, `loesch`,
`--voll`, `--alle`, `--nach`, `--durch`, `--datum`, `--geaendert`, `--selbsttest`.

## Format

```json
{"id": "auth:token-refresh", "keywords": ["token", "refresh", "auth state"], "note": "Check TokenStore first, not AuthService: the store holds the actual state.", "files": ["src/auth.ts"], "updated": "2026-06-11"}
{"id": "auth:expiry-test", "status": "pending", "task": "Expired tokens are not tested. Done when: a test fails on a stale token.", "keywords": ["token", "expiry", "test"], "xp_ref": "auth:token-refresh", "created": "2026-06-11", "done": null}
```

IDs are namespaced `domain:slug`, 3 to 8 keywords. `xp.py` rejects what does not hold:
text that starts with a date or stamp word (`MEASURED`, `STATUS` …; the date
belongs in its field), unknown `[[links]]`, a dead `xp_ref`, an unknown status.

### Field glossary

Some field and status names are German, so existing databases keep working.

| Name | Kind | Meaning |
|---|---|---|
| `alt` | insight field | Former IDs, kept after a merge; markers and links still resolve |
| `schicht` | to-do field | Layer, for projects that track layers |
| `ersetzt_durch` | to-do field | ID of the to-do that supersedes this one |
| `nach-bedarf` | status | "When needed": open, hidden from `open` without `--all` |
| `ersetzt` | status | Superseded; requires `ersetzt_durch` (`--by`) |

Other statuses: `pending`, `in_progress`, `done`.

## Markers

```js
// @xp:auth:token-refresh — refreshToken
function refreshToken() { ... }
```

Directly above the block, `@xp:<id>`, a dash, the symbol name. Marker ID and
database ID are identical. `check` reports markers without an entry.
