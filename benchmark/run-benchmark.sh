#!/bin/bash
# A/B(-CDE)-Benchmark: misst, ob/welcher Teil der Engineering-Schicht
# (XP-DB + Semantic Hooks + CLAUDE.md) Claudes Verhalten verbessert.
#
# Alle Arme laufen auf EINEM Worktree vom selben Commit; vor jedem Lauf wird
# zurueckgesetzt und arm-spezifisch gestrippt. Das echte Repo bleibt unberuehrt.
#
#   ./run-benchmark.sh [reps] [phase]
#     reps   Wiederholungen (default 1)
#     phase  main | ablation | all   (default main)
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
ENG_SRC="/Users/fritzheydt/Desktop/visual-planer"
TASKS_DIR="$HERE/tasks"
LOGS_DIR="$HERE/logs"
WT="$HERE/.work/wt"
BUDGET="${BUDGET:-2.00}"
REPS="${1:-1}"
PHASE="${2:-main}"

# Arme:  name | strip-spec (leer = engineered, keine Strippung)
MAIN_ARMS=( "engineered|" "bare|xp hooks claude" )
ABLATION_ARMS=( "only-xp|hooks claude" "only-hooks|xp claude" "only-claude|xp hooks" )
case "$PHASE" in
  main)     ARMS=( "${MAIN_ARMS[@]}" ) ;;
  ablation) ARMS=( "${ABLATION_ARMS[@]}" ) ;;
  all)      ARMS=( "${MAIN_ARMS[@]}" "${ABLATION_ARMS[@]}" ) ;;
  *) echo "phase muss main|ablation|all sein"; exit 1 ;;
esac

PIN=$(git -C "$ENG_SRC" rev-parse HEAD)
mkdir -p "$(dirname "$WT")"

cleanup() { git -C "$ENG_SRC" worktree remove --force "$WT" 2>/dev/null || true; }
trap cleanup EXIT
cleanup
git -C "$ENG_SRC" worktree add --detach "$WT" "$PIN" >/dev/null

echo "=== Benchmark | commit $PIN ==="
echo "Phase: $PHASE   Arme: $(echo "${ARMS[@]%%|*}")   Reps: $REPS   Budget: \$$BUDGET"
echo ""

for rep in $(seq 1 "$REPS"); do
  TS=$(date +%Y-%m-%d_%H-%M-%S)
  echo "── Rep $rep/$REPS  ($TS) ──"
  for task in "$TASKS_DIR"/*.md; do
    name=$(basename "$task" .md)
    prompt=$(cat "$task")
    for entry in "${ARMS[@]}"; do
      arm="${entry%%|*}"; spec="${entry#*|}"
      mkdir -p "$LOGS_DIR/$arm"
      git -C "$WT" reset --hard "$PIN" --quiet
      git -C "$WT" clean -fdq
      # shellcheck disable=SC2086
      [ -n "$spec" ] && "$HERE/strip-engineering.sh" "$WT" $spec >/dev/null
      echo "  → $name / $arm"
      ( cd "$WT" && claude -p "$prompt" \
          --dangerously-skip-permissions \
          --output-format stream-json --verbose \
          --max-budget-usd "$BUDGET" ) \
        > "$LOGS_DIR/$arm/${TS}_${name}.jsonl" 2>&1 || true
    done
  done
  echo ""
done

echo "=== Fertig ==="
echo "Auswerten:  python3 $HERE/analyze.py"
