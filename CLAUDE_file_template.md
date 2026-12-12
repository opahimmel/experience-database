# Global CLAUDE.md protocol

Without this section in `~/.claude/CLAUDE.md` the agent does not know *that* the databases exist and *when* to use them. Append it once:

```bash
sed -n '/^<!-- begin -->$/,/^<!-- end -->$/p' CLAUDE_file_template.md | sed '1d;$d' >> ~/.claude/CLAUDE.md
```

<!-- begin -->
## Navigation

If `.xp/db.jsonl` exists in the current repo root:

**Step 1 — XP database**
`python3 ~/.claude/tools/xp.py search <word> [--full]` searches IDs, keywords and text of XP and to-dos and transliterates umlauts. `xp.py map [domain]` gives the overview. On a hit: act immediately, no further lookup.

If the user names a concrete word → search it directly. If the user describes a problem without a code term → derive 2-3 candidate words first, then search.

**Step 2 — only if step 1 has no hit**
If `@xp:<id>` appears in the source: `xp.py search <id>`.

**Step 3 — only if step 2 has no hit**
Read file names from context and open the file.

**Before you write code into a file**: `grep "@boundary\|@invariant" <file>` — which constraints apply.

Principles apply while writing — not as a checklist while reading. If the task is "check whether X exists", one hit is enough.

New non-obvious knowledge surfaced → run `/xp-update`.

### To-dos

If `.xp/todo.jsonl` exists in the current repo root:

**Before every new task**: `xp.py search --todo <word>` — is it already running? Do not create it twice.

**Show open tasks**: `xp.py open`. No full read of the file.

**Change or close a task**: never edit the line by hand — run `/todo-update`.

New task noticed (the user names it, or it comes up while working) → run `/todo-update`, do not silently forget it.
<!-- end -->

## Why this shape

- **Act on the first hit.** The search returns the one line that already holds the answer; reading on costs context and changes nothing.
- **Search before reading files.** In the benchmark, the engineered arm made 22 % fewer `Read` calls.
- **Constraints are read at write time.** `@boundary` and `@invariant` sit in the code at the spot they protect; a grep on the target file shows them before the edit, not as a project-wide checklist.
- **The write path is the tool.** `xp.py` rejects over-long notes, appended text, dead links and typos in statuses; the hook reports anything written around it.
