## XP Database

If `.xp/db.jsonl` exists at the current repo root:

**Before the first file lookup**: `grep -i "<task-keyword>" .xp/db.jsonl`
Only on a hit: treat the entry as established knowledge — don't re-derive it.

**When `@xp:domain:slug` appears in grep output**: immediately run `grep "domain:slug" .xp/db.jsonl`. The marker appears automatically when you grep for the symbol name — it's the knowledge infusion for this concept.

Discovered new non-obvious knowledge → call `/xp-update`.
