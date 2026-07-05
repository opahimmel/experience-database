# XP-System für AI-Agenten

Ein Agent liest dieselbe Codebasis immer wieder neu. Jede Session beginnt bei null:
welche Zusammenhänge gelten, welche Fallen existieren, wo man anfangen muss — alles
wird neu hergeleitet, obwohl es letzte Woche schon einmal verstanden wurde.

Das XP-System macht dieses Wissen **greppable**. Ein Agent sucht nach seinem
Aufgaben-Keyword in `.xp/db.jsonl` und bekommt nur die relevante Zeile zurück —
nicht die ganze Datei, nicht die ganze Codebasis. Verstehen wird persistent statt
pro Session neu erkauft.

---

## Wie es funktioniert

**Schicht 1 — Datenbank** (`.xp/db.jsonl` im Repo-Root)
Eine Zeile pro Insight, grep-kompatibel:

```json
{"id": "auth:token-refresh", "keywords": ["token", "refresh", "auth", "session"], "note": "TokenStore zuerst prüfen, nicht AuthService — der Store hält den tatsächlichen State.", "files": ["src/auth.ts"], "file_hash": "abc123", "updated": "2026-06-11"}
```

**Schicht 2 — Marker im Code** (`@xp:domain:slug`)
Direkt über dem relevanten Symbol. Grept ein Agent nach dem Symbolnamen, sieht er
den Marker und weiß: dazu gibt es einen Eintrag.

**Schicht 3 — CLAUDE.md-Protokoll**
Ohne eine Instruktion, die dem Agenten sagt *dass* die Datenbank existiert und
*wann* er sie konsultieren soll, ist Schicht 1+2 tote Infrastruktur. Das Protokoll
gehört ins globale und ins Projekt-`CLAUDE.md` — siehe [`CLAUDE_global_template.md`](CLAUDE_global_template.md).

Keine Schicht ersetzt die andere. Zusammen entsteht ein demand-driven Gedächtnis:
der Agent bekommt genau dann etwas, wenn er danach sucht — nicht bulk-geladen bei
jeder Session.

---

## Die Skills

| Skill | Wann |
|-------|------|
| `/xp-index` | Einmalig pro Repo — legt `.xp/db.jsonl` an (falls nötig) und indiziert die Codebasis in einem schnellen ersten Durchgang (ein Kandidat pro Datei) |
| `/xp-update` | Nach jeder Session — schreibt neues Wissen aus der aktuellen Arbeit ein |

## Installation

**Als Plugin (empfohlen):**

```
/plugin marketplace add opahimmel/architecture-skills
/plugin install xp-system@architecture-skills
```

**Manuell** (falls kein Plugin-Marketplace verfügbar ist):

```bash
cp -r xp-system/skills/xp-index  ~/.claude/skills/
cp -r xp-system/skills/xp-update ~/.claude/skills/
```

In beiden Fällen zusätzlich, einmalig, das globale CLAUDE.md-Protokoll einbinden —
ohne diese Instruktion weiß der Agent nicht, *dass* die Datenbank existiert und
*wann* er sie konsultieren soll (Schicht 3, siehe oben):

```bash
cat CLAUDE_global_template.md >> ~/.claude/CLAUDE.md
```

Danach im Projekt-Root `/xp-index` ausführen, um `.xp/db.jsonl` anzulegen und die
Codebasis initial zu befüllen. Nach jeder Session: `/xp-update`.

Details zu Datenbankformat und Marker-Konvention: [`xp-system/README.md`](xp-system/README.md).

---

## Der Mehrwert: Benchmark

Behauptungen über Agent-Verhalten sind billig. Deshalb liegt in [`benchmark/`](benchmark)
ein A/B-Test: derselbe Task, derselbe Agent, derselbe Commit — einmal mit
Environment-Engineering-Schicht (XP-DB + Navigationsprotokoll), einmal ohne
("bare"). Gemessen an einer realen externen Codebasis, 6 Tasks, mehrere Wiederholungen.

### Ergebnis (30 bare-Läufe vs. 24 engineered-Läufe)

| Arm | n | ok | Kosten ($, ±sd) | Turns (±sd) | Tools | Reads |
|-----|---|----|----|----|----|----|
| bare | 30 | 26/30 | 0.712 ± 0.402 | 15.5 ± 9.5 | 14.5 | 4.7 |
| engineered | 24 | 24/24 | 0.734 ± 0.354 | 15.1 ± 8.7 | 14.1 | 3.7 |

Vorteil ggü. bare: **Reads −22 %**, Turns −3 %, Tools −3 %, Kosten +3 % (die Streuung
ist größer als der Unterschied — bei diesem Sample-Umfang ein Wash).

**Was zählt, ist nicht der Cost-Delta — es ist die Completion-Rate.** `bare`
scheitert in 4 von 30 Läufen (Budget aufgebraucht, falscher Pfad, aufgegeben).
`engineered` scheitert in keinem einzigen der 24 Läufe. Der Agent verirrt sich
seltener, weil er beim ersten Grep in `.xp/db.jsonl` bereits die Antwort findet
statt sie über zusätzliche Tool-Calls neu zu erschließen — sichtbar an den 22 %
weniger `Read`-Aufrufen.

Reproduzieren / erweitern:

```bash
./benchmark/run-benchmark.sh <reps> main       # bare vs. engineered
./benchmark/run-benchmark.sh <reps> ablation   # isoliert einzelne Komponenten
python3 benchmark/analyze.py                   # Auswertung aller Logs unter benchmark/logs/
```

Die `ablation`-Phase existiert im Script, wurde für dieses Sample aber noch nicht
gefahren — sie würde ausweisen, wie viel vom Effekt allein auf die XP-Datenbank
entfällt. Rohdaten aller bisherigen Läufe liegen unter `benchmark/logs/`.

---

## Voraussetzungen

[Claude Code](https://code.claude.com) mit Plugin-Support (`/plugin`-Kommandos).

## Mitwirken

Issues und Pull Requests sind willkommen — besonders zusätzliche Benchmark-Läufe
(auch gegen andere Codebasen) oder die noch offene `ablation`-Phase.

## Lizenz

[MIT](LICENSE)
