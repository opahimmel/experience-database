---
name: xp-index
description: Sets up the XP database (.xp/db.jsonl) and indexes the whole codebase in a fast first pass — one candidate entry per file, for immediately visible value. Use with /xp-index, when a repo has no .xp/db.jsonl yet, or when a fresh codebase should be fully taken into the XP system.
---

# xp-index

Set up the infrastructure, then go wide instead of deep. Goal of pass 1: every file has an entry before time goes into detail.

## Check the prerequisite

```bash
ls .xp/db.jsonl 2>/dev/null
```

Exists → go to pass 1 (add/update instead of creating). Does not exist → setup first.

## Setup (once)

```bash
mkdir -p .xp && touch .xp/db.jsonl
```

Empty `db.jsonl`, no example entry. If `~/.claude/CLAUDE.md` has no `## Navigation` section yet (`grep -q "## Navigation" ~/.claude/CLAUDE.md`), append the protocol from `CLAUDE_file_template.md` in this repo, or at least:

```markdown
## Navigation

If `.xp/db.jsonl` exists in the repo root: `python3 ~/.claude/tools/xp.py search <word> [--full]` first. On a hit: act, no further lookup. `@xp:<id>` in code → `xp.py search <id>`.
Before writing code into a file: `grep "@boundary\|@invariant" <file>`.
```

## Pass 1 — breadth before depth

### 1. Map the codebase

```bash
find . -type f \( -name "*.ts" -o -name "*.tsx" -o -name "*.js" -o -name "*.py" -o -name "*.go" -o -name "*.rs" \) \
  ! -path "*/node_modules/*" ! -path "*/.xp/*" ! -path "*/dist/*" ! -path "*/build/*" ! -path "*/__pycache__/*" \
  | sort
```

Existing entries: `python3 ~/.claude/tools/xp.py map --all`. Skip a file if its last commit (`git log -1 --format=%cs -- <file>`) is not newer than the `updated` of its entry.

### 2. Derive domains

Group by directory structure, one domain prefix per group (`auth`, `ui`, `api`, `store`, `util` …). Flat structure → file name as domain. Fit the project, do not force a schema.

### 3. Exactly one candidate per file

No symbol sweep per file. For each file pick the **one** element with the most semantic weight (main export, central class/function, core data structure) and write one entry for it. Everything else waits for a later, deeper pass.

**Skip the file (no entry) if:** test file, generated code, pure re-exports, or no standalone semantic weight (only type aliases, barrel file).

### 4. Entry format

```json
{"id": "domain:slug", "keywords": ["natural", "search", "terms"], "note": "Semantic role. Connections and why. Traps or implicit contracts.", "files": ["src/relevant.ts"]}
```

The note answers in one or two sentences: what it is semantically, what it connects to, what the code does not say (traps, implicit contracts).

`keywords` are the main search surface. Write them from both directions: how someone experiences the symptom or describes the task, AND how the code names it. The user knows one, the agent the other. Goal: a search for `"order"` hits `sequencer:resolve-chain`, and so does a search for `"renderImageSequences"`. 3 to 8 keywords, lowercase.

Write only through the tool; it checks the rules and sets `updated` (core sentence first, at most 600 characters; several lines: `-` and JSON lines on stdin):

```bash
python3 ~/.claude/tools/xp.py xp '<JSON>'
```

### 5. Order

Domain by domain. Within a domain: file by file, one entry, move on.

### 6. Final report

```
XP index pass 1 done
────────────────────
Files scanned:   142
Entries new:      98
Entries updated:   6
Skipped:          38

Domains: auth (12), ui (34), api (21), store (18), util (13)
```

Then list all new entries compactly: id plus the first half of the note.

## After that

More symbols per file (pass 2, depth) or single insights go through `/xp-update`.
