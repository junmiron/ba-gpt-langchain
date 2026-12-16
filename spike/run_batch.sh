#!/usr/bin/env bash
# RS1 batch: the 17 runs remaining after calibration (vague-1 rep 1).
# Launch ONLY after the owner confirms the calibration report (owner D5).
# Serial; one log per run; continues past a failed run (exit code recorded).
set -u

RS1="/d/Code/Tools/scratch/Ba_langchain/spikes"
PY="D:/Code/Ba_gpt/Ba_langchain/.venv/Scripts/python.exe"
# Windows-style path: native python.exe does NOT get MSYS path conversion (args pass through
# raw), so an /d/... script path makes python exit 2 with "can't open file".
HARNESS="D:/Code/Tools/scratch/Ba_langchain/spikes/rs1/spike/harness.py"
RUNS="$RS1/rs1-runs"

cd /d/Code/Ba_gpt/Ba_langchain || exit 1
unset BA_CONFIG
export STRATA_BASE_URL="http://127.0.0.1:8080/v1"
export STRATA_MODEL="Qwen4-35B-A3B"
export STRATA_REQUEST_TIMEOUT_S=300

# idea rep — calibration (vague-1 1) already run; 17 remain.
PLAN=(
  "clear-1 1" "clear-1 2" "clear-1 3"
  "vague-1 2" "vague-1 3"
  "clear-2 1" "clear-2 2" "clear-2 3"
  "vague-2 1" "vague-2 2" "vague-2 3"
  "faint-1 1" "faint-1 2" "faint-1 3"
  "faint-2 1" "faint-2 2" "faint-2 3"
)

echo "=== RS1 batch start $(date) ==="
for entry in "${PLAN[@]}"; do
  set -- $entry
  idea="$1"; rep="$2"
  dir="$RUNS/${idea}-r${rep}"
  mkdir -p "$dir"
  echo "--- ${idea} rep ${rep} start $(date) ---"
  "$PY" "$HARNESS" --idea "$idea" --rep "$rep" >> "$dir/harness.log" 2>&1
  code=$?
  echo "--- ${idea} rep ${rep} exit=${code} end $(date) ---"
done
echo "=== RS1 batch done $(date) ==="