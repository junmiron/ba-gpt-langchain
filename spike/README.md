# RS1 baseline spike — idea refiner (BA-GPT)

Pre-registered baseline measurement for the idea-refiner proposal (design 2026-12-12):
runs the **current direct interview** (no refiner exists) against 6 synthetic ideas with
hidden ground truth, 3 reps each (18 runs), to answer the headroom question in design §11.

- **Protocol:** `DECISION_RULE.md` — committed before any run (owner rule). Metrics,
  matching protocol, turn cap/stopping rule, persona fidelity gate, decision thresholds.
- **Ideas + ground truth:** `_build_ideas.py` → `ideas.json` (evaluator-side; never enters
  the brief or session state).
- **Personas:** `_build_personas.py` → `personas/<idea-id>.md.j2` (limited-knowledge: the
  fact list verbatim + level behaviour rules; regenerated from ideas.json, so drift is
  structurally impossible).
- **Harness:** `harness.py` — drives the product engine directly (no server): staged
  prompts per run, leg-local config (repo `config.yaml` untouched — owner D4), snapshot at
  the `interview_handoff` event, deterministic matching + labelled Qwen judge, leak check,
  artifacts under `../rs1-runs/<idea>-r<rep>/`.
- **Batch:** `run_batch.sh` — the 17 runs remaining after calibration (`vague-1` rep 1).
  Launch ONLY after the owner confirms the calibration report.

## Running

```bash
cd /d/Code/Ba_gpt/Ba_langchain && unset BA_CONFIG
export STRATA_BASE_URL="http://127.0.0.1:8080/v1" STRATA_MODEL="Qwen4-35B-A3B" STRATA_REQUEST_TIMEOUT_S=300
PY=D:/Code/Ba_gpt/Ba_langchain/.venv/Scripts/python.exe
# calibration (single run):
$PY D:/Code/Tools/scratch/Ba_langchain/spikes/rs1/spike/harness.py --idea vague-1 --rep 1 --calibration
# batch (after owner confirmation):
bash D:/Code/Tools/scratch/Ba_langchain/spikes/rs1/spike/run_batch.sh
```

The worktree is locked (AGENTS §9a): only the owning session removes it after the spike.
Product code = main @ `47b305f` (editable install); the worktree holds spike assets only.
No push, no merge, no main (owner D5).