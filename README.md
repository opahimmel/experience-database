# XP-System for AI Agents

An agent re-reads the same codebase over and over. Every session starts from zero:
which relationships hold, which traps exist, where to begin — all re-derived, even
though it was already understood last week.

The XP-System makes that knowledge **greppable**. An agent searches its task
keyword in `.xp/db.jsonl` and gets back only the relevant line — not the whole
file, not the whole codebase. Understanding becomes persistent instead of being
re-bought every session.

---

## How it works

**Layer 1 — Database** (`.xp/db.jsonl` at the repo root)
One line per insight, grep-compatible:

```json
{"id": "auth:token-refresh", "keywords": ["token", "refresh", "auth", "session"], "note": "Check TokenStore first, not AuthService — the store holds the actual state.", "files": ["src/auth.ts"], "file_hash": "abc123", "updated": "2026-06-11"}
```

**Layer 2 — Markers in code** (`@xp:domain:slug`)
Directly above the relevant symbol. When an agent greps for the symbol name, it
sees the marker and knows: there's an entry for this.

**Layer 3 — CLAUDE.md protocol**
Without an instruction that tells the agent *that* the database exists and *when*
to consult it, layers 1+2 are dead infrastructure. The protocol belongs in both
the global and the project `CLAUDE.md` — see
[`CLAUDE_file_template.md`](CLAUDE_file_template.md).

Keep CLAUDE.md itself lean — it's an initial orientation, not a knowledge store.
The accumulated knowledge lives in the XP database; CLAUDE.md's job is precise
per-session onboarding: this is the project, these are the principles, and
here's where to find what's already known.

No layer replaces the other. Together they form a demand-driven memory: the
agent gets exactly what it's looking for, exactly when it looks — not bulk-loaded
every session.

---

## Why not a codebase graph tool?

Tools like Codegraph, Beads, or other "Context Architecture" / "Codified Context"
approaches model *structure* — call graphs, dependency trees, symbol relationships.
That's useful, and orthogonal to what the XP-System does.

The XP-System doesn't map structure — it stores **judgment calls that structure
can't express**: "check TokenStore first, not AuthService — the store holds the
actual state" is not a graph edge, it's an insight someone paid for once by
getting it wrong. A dependency graph tells you `AuthService` imports `TokenStore`;
it won't tell you which one to trust. That's the gap layer 1 + layer 2 fill, and
why lookup is a flat, greppable keyword search instead of a graph traversal — the
agent doesn't need to walk relationships, it needs the one line that already
contains the answer.

---

## The skills

| Skill | When |
|-------|------|
| `/xp-index` | Once per repo — creates `.xp/db.jsonl` (if needed) and indexes the codebase in a fast first pass (one candidate per file) |
| `/xp-update` | After every session — writes new knowledge from the current work |

## Installation

**As a plugin (recommended):**

```
/plugin marketplace add opahimmel/architecture-skills
/plugin install xp-system@architecture-skills
```

**Manually** (if no plugin marketplace is available):

```bash
cp -r xp-system/skills/xp-index  ~/.claude/skills/
cp -r xp-system/skills/xp-update ~/.claude/skills/
```

Either way, also add the global CLAUDE.md protocol once — without this
instruction the agent doesn't know *that* the database exists and *when* to
consult it (layer 3, see above):

```bash
cat CLAUDE_file_template.md >> ~/.claude/CLAUDE.md
```

Then run `/xp-index` in the project root to create `.xp/db.jsonl` and do the
initial codebase pass. After every session: `/xp-update`.

Details on the database format and marker convention:
[`xp-system/README.md`](xp-system/README.md).

---

## The payoff: benchmark

Claims about agent behavior are cheap. That's why [`benchmark/`](benchmark)
contains an A/B test: same task, same agent, same commit — once with the
environment-engineering layer (XP-DB + navigation protocol), once without
("bare"). Measured against a real external codebase, 6 tasks, multiple repeats.

### Result (30 bare runs vs. 24 engineered runs)

| Arm | n | ok | Cost ($, ±sd) | Turns (±sd) | Tools | Reads |
|-----|---|----|----|----|----|----|
| bare | 30 | 26/30 | 0.712 ± 0.402 | 15.5 ± 9.5 | 14.5 | 4.7 |
| engineered | 24 | 24/24 | 0.734 ± 0.354 | 15.1 ± 8.7 | 14.1 | 3.7 |

Advantage over bare: **Reads −22%**, Turns −3%, Tools −3%, Cost +3% (the spread
is larger than the difference — a wash at this sample size).

**What matters isn't the cost delta — it's the completion rate.** `bare` fails
in 4 of 30 runs (ran out of budget, wrong path, gave up). `engineered` fails in
none of the 24 runs. The agent gets lost less often, because the first grep in
`.xp/db.jsonl` already returns the answer instead of re-deriving it through
extra tool calls — visible in the 22% fewer `Read` calls.

Reproduce / extend:

```bash
./benchmark/run-benchmark.sh <reps> main       # bare vs. engineered
./benchmark/run-benchmark.sh <reps> ablation   # isolates individual components
python3 benchmark/analyze.py                   # analysis of all logs under benchmark/logs/
```

The `ablation` phase exists in the script but hasn't been run for this sample
yet — it would show how much of the effect is attributable to the XP database
alone. Raw data from all runs so far lives under `benchmark/logs/`.

---

## Requirements

[Claude Code](https://code.claude.com) with plugin support (`/plugin` commands).

## Contributing

Issues and pull requests are welcome — especially additional benchmark runs
(including against other codebases) or the still-open `ablation` phase.

## License

[MIT](LICENSE)
