#!/bin/bash
# Strippt einzelne Komponenten der Engineering-Schicht aus einem Worktree.
# Komponenten: xp | hooks | claude. Ohne Angabe -> alle drei (= bare).
# Idempotent: nach jedem `git reset --hard` erneut aufrufen.
#
#   strip-engineering.sh <wt>                 # bare: alles weg
#   strip-engineering.sh <wt> hooks claude    # nur XP behalten (only-xp)
set -euo pipefail

WT="${1:?Usage: strip-engineering.sh <worktree-dir> [xp] [hooks] [claude]}"
shift
COMPONENTS=("$@")
[ ${#COMPONENTS[@]} -eq 0 ] && COMPONENTS=(xp hooks claude)

for c in "${COMPONENTS[@]}"; do
  case "$c" in
    xp)
      # DB leeren (Datei bleibt, damit `grep .xp/db.jsonl` keinen Fehler wirft)
      : > "$WT/.xp/db.jsonl" ;;
    claude)
      rm -f  "$WT/CLAUDE.md" "$WT/SHARED_VOCAB.md"
      rm -rf "$WT/agent-kontext" ;;
    hooks)
      # JSDoc-Hook-Zeilen (`* @domain: ...`) aus dem Quellcode strippen
      grep -rlE '@(domain|owns|routing|boundary|extend|invariant|depends)' \
        "$WT/src" --include='*.ts' 2>/dev/null \
        | while read -r f; do
            sed -i '' -E '/^[[:space:]]*\*[[:space:]]*@(domain|owns|routing|boundary|extend|invariant|depends):/d' "$f"
          done ;;
    *)
      echo "unbekannte Komponente: $c" >&2; exit 1 ;;
  esac
done

echo "  ✓ gestrippt ($WT): ${COMPONENTS[*]}"
