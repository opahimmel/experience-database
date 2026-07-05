# XP-System

Agents re-read the same codebase over and over — which relationships hold, which
traps exist, where to begin. The XP-System makes non-obvious insights greppable,
so an agent can look things up on demand instead of loading everything.

## How it works

**Layer 1 — Database** (`.xp/db.jsonl` at the repo root)
One line per insight, grep-compatible. The agent greps its task keyword and gets
back only the relevant lines — not the whole file.

**Layer 2 — Markers in code** (`@xp:slug`)
Directly above the relevant block. When an agent reads the code, it sees the
marker and knows: there's an entry for this. A second discovery route, starting
from the code.

## Installation

### 1. Install the skills

**As a plugin (recommended):**

```
/plugin marketplace add opahimmel/architecture-skills
/plugin install xp-system@architecture-skills
```

**Manually:** copy both folders to `~/.claude/skills/`:

```
skills/xp-index/  →  ~/.claude/skills/xp-index/
skills/xp-update/ →  ~/.claude/skills/xp-update/
```

### 2. Extend the global CLAUDE.md

Add the following section to `~/.claude/CLAUDE.md`:

```markdown
## XP Database

If `.xp/db.jsonl` exists at the current repo root:

**Before the first file lookup**: `grep -i "<task-keyword>" .xp/db.jsonl`
Only on a hit: read the entry and treat it as established knowledge — don't re-derive it.

**When reading code**: an `@xp:slug` marker in a comment → immediately run `grep "slug" .xp/db.jsonl`.

Discovered new non-obvious knowledge → call `/xp-update`.
```

Without this section, agents don't know that the database exists or how to use it.

## Usage

| Command | When |
|---------|------|
| `/xp-index` | Once per repo — creates `.xp/db.jsonl` and the project CLAUDE.md section, then indexes the codebase in a fast first pass |
| `/xp-update` | After every session — writes new insights directly, then shows what was entered |

## Database format

```json
{"id": "auth:token-refresh", "note": "Check TokenStore first, not AuthService — the store holds the actual state.", "files": ["src/auth.ts"], "file_hash": "abc123", "updated": "2026-06-11"}
```

`id` is namespaced: `domain:slug`. `files` and `file_hash` anchor the entry to the code.

## Marker convention

```js
// @xp:auth:token-refresh — refreshToken
function refreshToken() { ... }
```

Marker format: `@xp:<id>` — the `id` is namespaced (`domain:slug`), followed by a
dash and the symbol name in the comment. Marker `id` and database `id` are
identical.
