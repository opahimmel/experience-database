#!/usr/bin/env python3
"""
Wertet alle Arme unter logs/ aus (bare, engineered, only-xp, ...).
Aggregiert ueber Wiederholungen und Tasks und benennt den Vorteil in Zahlen:
Kosten, Turns, Navigation, Streuung. Vergleich immer gegen `bare`.

  python3 analyze.py            # alle Logs
  python3 analyze.py 2026-06-22 # nur Timestamps, die den String enthalten
"""

import json
import statistics as st
import sys
from pathlib import Path

LOGS = Path(__file__).parent / "logs"


def parse(path: Path) -> dict | None:
    events = []
    try:
        for line in open(path):
            line = line.strip()
            if line:
                try:
                    events.append(json.loads(line))
                except json.JSONDecodeError:
                    pass
    except FileNotFoundError:
        return None

    tools = [it for e in events if e.get("type") == "assistant"
             for it in e.get("message", {}).get("content", [])
             if it.get("type") == "tool_use"]
    names = [t.get("name", "") for t in tools]
    bash = [t.get("input", {}).get("command", "") for t in tools if t.get("name") == "Bash"]

    result = next((e for e in reversed(events) if e.get("type") == "result"), None)
    sub = result.get("subtype") if result else "no_result"
    return {
        "tools": len(tools),
        "reads": names.count("Read"),
        "grepped_xp": any(".xp/db.jsonl" in c for c in bash),
        "cost": result.get("total_cost_usd", 0.0) if result else 0.0,
        "turns": result.get("num_turns", 0) if result else 0,
        "completed": sub == "success",
        "budget_hit": sub == "error_max_budget_usd",
    }


def agg(rows: list[dict]) -> dict:
    n = len(rows)
    cost = [r["cost"] for r in rows]
    turns = [r["turns"] for r in rows]
    return {
        "n": n,
        "ok": sum(r["completed"] for r in rows),
        "budget": sum(r["budget_hit"] for r in rows),
        "cost": st.mean(cost),
        "cost_sd": st.pstdev(cost),
        "turns": st.mean(turns),
        "turns_sd": st.pstdev(turns),
        "tools": st.mean(r["tools"] for r in rows),
        "reads": st.mean(r["reads"] for r in rows),
    }


def main(timestamp: str | None = None):
    arms = {}
    for d in sorted(LOGS.iterdir()):
        if not d.is_dir():
            continue
        rows = []
        for f in sorted(d.glob("*.jsonl")):
            if timestamp and timestamp not in f.name:
                continue
            r = parse(f)
            if r:
                rows.append(r)
        if rows:
            arms[d.name] = agg(rows)

    if not arms:
        print("Keine Logs gefunden.")
        return

    print(f"\n{'Arm':<14}{'n':<4}{'ok':<5}{'Cost$(±sd)':<18}"
          f"{'Turns(±sd)':<16}{'Tools':<7}{'Reads':<7}")
    print("-" * 70)
    order = sorted(arms, key=lambda a: (a != "bare", a != "engineered", a))
    for a in order:
        m = arms[a]
        cost = f"{m['cost']:.3f}±{m['cost_sd']:.3f}"
        turns = f"{m['turns']:.1f}±{m['turns_sd']:.1f}"
        print(f"{a:<14}{m['n']:<4}{m['ok']:<5}{cost:<18}{turns:<16}"
              f"{m['tools']:<7.1f}{m['reads']:<7.1f}")

    if "bare" in arms:
        b = arms["bare"]
        print(f"\nVorteil ggue. bare (negativ = weniger Aufwand):")
        for a in order:
            if a == "bare":
                continue
            m = arms[a]
            def d(k):
                return f"{100*(m[k]-b[k])/b[k]:+.0f}%" if b[k] else "n/a"
            print(f"  {a:<14} Kosten {d('cost'):<7} Turns {d('turns'):<7} "
                  f"Tools {d('tools'):<7} Reads {d('reads')}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
