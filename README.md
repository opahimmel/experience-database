# Environment Engineering for AI coding agents

Every session an agent starts from zero: which relationships hold, which traps exist,
where to begin. You can keep explaining it — or build the **environment in which a fresh
agent decides correctly without you**.

This repo is that environment as a Claude Code plugin: one stdlib-only tool (`xp.py`),
five skills, a hook, and a CLAUDE.md protocol. Two principles run through all of it:

- **Measure before you build.** Usage comes from session logs, results from a benchmark, not from impressions.
- **The checker is never the checked.** The agent writes through a tool that rejects bad entries; a hook reports anything written around it.

---

## The layers

| Layer | Role | Tool |
|---|---|---|
| Global `~/.claude/CLAUDE.md` | how the agent navigates, when it looks things up | [`CLAUDE_file_template.md`](CLAUDE_file_template.md) |
| Project `CLAUDE.md` | what the project is, what must never happen, how to check | `/update-claude-file` (≤ 40 lines) |
| `.xp/db.jsonl` | what holds and why: traps, decisions, refuted ideas | `xp.py`, `/xp-index`, `/xp-update` |
| `.xp/todo.jsonl` | what is open | `xp.py`, `/todo-index`, `/todo-update` |
| `@xp` / `@boundary` / `@invariant` in code | bridge from code to knowledge, constraints at the spot | convention in `/xp-update` |
| Check command | the agent verifies its own change | `xp.py check`, one self-check per project |

No layer replaces another. CLAUDE.md is the lean entry point; knowledge lives in the
database and is fetched on demand — the agent greps its task keyword and gets back only
the relevant line, not the whole file, not the whole codebase.

```json
{"id": "auth:token-refresh", "keywords": ["token", "refresh", "session"], "note": "Check TokenStore first, not AuthService — the store holds the actual state.", "files": ["src/auth.ts"], "updated": "2026-06-11"}
```

## Why not a codebase graph tool?

Graph tools model *structure* — call graphs, dependency trees. That is useful and
orthogonal. The XP database stores **judgment calls that structure can't express**:
"check TokenStore first, not AuthService" is not a graph edge, it is an insight someone
paid for once by getting it wrong. A dependency graph tells you `AuthService` imports
`TokenStore`; it won't tell you which one to trust.

---

## Installation

```
/plugin marketplace add opahimmel/experience-database
/plugin install xp-system@experience-database
```

The plugin links `xp.py` to `~/.claude/tools/xp.py` at session start (it never replaces
a real file there) and runs its hook after every edit. Then add the protocol once:

```bash
sed -n '/^<!-- begin -->$/,/^<!-- end -->$/p' CLAUDE_file_template.md | sed '1d;$d' >> ~/.claude/CLAUDE.md
```

In a project: `/xp-index` (and `/todo-index` if you want to-dos). After a session: `/xp-update`.

**Manual install** (or to hack on it): clone the repo and symlink
`xp-system/bin/xp.py` to `~/.claude/tools/xp.py` and each folder in `xp-system/skills/`
into `~/.claude/skills/`. Add the `PostToolUse` hook from
[`xp-system/hooks/hooks.json`](xp-system/hooks/hooks.json) to `~/.claude/settings.json`.

Check the tool: `python3 ~/.claude/tools/xp.py --selftest`. Details on format and markers:
[`xp-system/README.md`](xp-system/README.md).

## When it pays

Not every project needs every layer. A small project needs a ~15-line CLAUDE.md with a
check command. The XP database pays from about the fifth session, or the first time you
think "we had this already".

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
