---
name: xp-index
description: Richtet die XP-Datenbank ein (.xp/db.jsonl) und indiziert die gesamte Codebasis in einem schnellen ersten Durchgang — ein Kandidaten-Eintrag pro Datei, für sofort sichtbaren Nutzen. Nutze es mit /xp-index, oder wenn ein Repo noch keine .xp/db.jsonl hat, oder wenn eine frische Codebasis vollständig ins XP-System aufgenommen werden soll.
---

# xp-index

Ersetzt `xp-setup` + `xp-scan` als ein Durchlauf: Infrastruktur anlegen, dann sofort
breite Abdeckung statt tiefer Einzeldatei-Analyse. Ziel von Pass 1: jede Datei hat
einen Eintrag, bevor Zeit in Detailtiefe fließt.

## Voraussetzung prüfen

```bash
ls .xp/db.jsonl 2>/dev/null
```

Existiert bereits → weiter zu Pass 1 (Ergänzung/Update statt Neuanlage).
Existiert nicht → Setup zuerst.

## Setup (einmalig)

```bash
mkdir -p .xp
```

Leere `db.jsonl` anlegen. Kein Beispiel-Eintrag.

Wenn `CLAUDE.md` im Repo-Root existiert, folgenden Abschnitt anhängen (sonst neu anlegen):

```markdown
## XP-Datenbank

Wenn `.xp/db.jsonl` existiert:

- Vor dem ersten File-Lookup: `grep -i "<aufgaben-keyword>" .xp/db.jsonl`
- Eintrag lesen und als gesichertes Wissen behandeln — nicht neu herleiten
```

## Pass 1 — Breite vor Tiefe

### 1. Codebasis kartieren

```bash
find . -type f \( -name "*.ts" -o -name "*.tsx" -o -name "*.js" -o -name "*.py" -o -name "*.go" -o -name "*.rs" \) \
  ! -path "*/node_modules/*" ! -path "*/.xp/*" ! -path "*/dist/*" ! -path "*/build/*" ! -path "*/__pycache__/*" \
  | sort
```

Bereits vorhandene Einträge laden: `cat .xp/db.jsonl 2>/dev/null` — Dateien mit
unverändertem `file_hash` überspringen.

### 2. Domains ableiten

Gruppiere nach Verzeichnis-Struktur, Domain-Prefix pro Gruppe (`auth`, `ui`, `api`, `store`, `util` …).
Flache Struktur → Dateiname als Domain. Kein Schema erzwingen, an Projektstruktur anpassen.

### 3. Pro Datei genau ein Kandidat

Kein Symbol-Sweep pro Datei. Für jede Datei: das **eine** Element mit dem größten
semantischen Gewicht auswählen (der Hauptexport, die zentrale Klasse/Funktion, die
Kern-Datenstruktur) und dafür einen Eintrag schreiben. Alles andere in der Datei
bleibt für einen späteren, tieferen Durchgang liegen.

**Datei überspringen (kein Eintrag), wenn:**
- Testdatei, generierter Code, reine Re-Exports
- Datei ohne eigenständiges semantisches Gewicht (z.B. nur Typ-Aliase, Barrel-Datei)

### 4. Eintrag-Format

```json
{"id": "domain:slug", "keywords": ["natürlichsprachige", "suchbegriffe", "deutsch+englisch"], "note": "Semantische Rolle. Connections + warum. Fallen oder implizite Verträge.", "files": ["src/relevant.ts"], "file_hash": "abc123", "updated": "YYYY-MM-DD"}
```

Note beantwortet in ein bis zwei Sätzen: was es semantisch ist, womit es
verbunden ist, was nicht im Code steht (Fallen, implizite Verträge).

`keywords` — **das ist die einzige Suchoberfläche**. Lookup greift ausschließlich
auf dieses Feld. Wer hier fehlt, wird nie gefunden. Schreibe Keywords aus beiden
Richtungen: wie jemand das Symptom erlebt oder die Aufgabe beschreibt — UND wie
der Code es nennt. Der User kennt das eine, der Agent das andere. Beide gehören
in denselben Array. Ziel: Suche nach `"reihenfolge"` trifft den Eintrag
`sequencer:resolve-chain`, Suche nach `"renderImageSequences"` trifft denselben.
Mindestens 3, maximal 8 Keywords pro Eintrag.

File-Hash: `git hash-object <file>`

### 5. Reihenfolge

Domain-weise durchgehen. Innerhalb einer Domain: Datei für Datei, ein Eintrag,
weiter — keine Pause für Vollständigkeit innerhalb einer Datei.

### 6. Abschluss-Report

```
XP-Index Pass 1 abgeschlossen
──────────────────────────────
Dateien gescannt:   142
Einträge neu:        98
Einträge updated:     6
Übersprungen:        38

Domains: auth (12), ui (34), api (21), store (18), util (13)
```

Alle neuen Einträge kompakt auflisten — id + erste Hälfte der Note.

## Danach

Weitere Symbole pro Datei (Pass 2, Tiefe) oder einzelne Wissens-Infusionen laufen
über `/xp-update` — nicht Teil dieses Skills.
