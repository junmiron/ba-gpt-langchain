# Local Evaluation Harness (`scripts/eval/`)

Test-only evaluation stack and JSONL comparison utilities (Design Section 15.5, Spike Plan Section 3 & Section 5).
Never required for production runs or CI. All pipeline logging stays off by default unless `BA_EVAL_ENABLED=1` is set.

## Licence & OSS Evaluators
- **Core licence**: Core Langfuse web/worker/SDK code outside `ee/` directories is licensed under the **MIT Expat** licence (`https://github.com/langfuse/langfuse/blob/main/LICENSE`).
- **LLM-as-a-judge in self-hosted OSS**: Included in the MIT open-source self-hosted edition without a commercial licence key (`https://langfuse.com/docs/evaluation/overview`). Enterprise-only restrictions cover features such as enterprise SSO/RBAC, audit logs, and advanced retention (`https://langfuse.com/self-hosting/licensing`).
- **Pinned Compose images**: `docker.langfuse.com/langfuse/langfuse:4.97.0`, `docker.langfuse.com/langfuse/langfuse-worker:4.97.0`, `docker.io/clickhouse/clickhouse-server:26.3.62.3`, `cgr.dev/chainguard/minio@sha256:04f024731e8b33f8a4e6a43716f857a78df832ac652a95067502f89beb32f2b2`, `docker.io/redis:7.4-alpine`, `docker.io/postgres:17.4-alpine`. All host ports bind strictly to `127.0.0.1`.

## Quickstart (JSONL-only, zero containers)

```powershell
$env:BA_EVAL_ENABLED = "1"
.venv/Scripts/python.exe scripts/eval/dummy_run.py --runs-dir .scratch/eval/runs --run-id smoke-1
.venv/Scripts/python.exe scripts/eval/compare_runs.py --runs-dir .scratch/eval/runs
```

## Local Langfuse (Docker Compose, localhost-only)

1. Install the optional dev extra (never a runtime dependency):

   ```powershell
   uv pip install -p .venv/Scripts/python.exe -e ".[eval]"
   ```

2. Generate local secrets and headless init credentials (written to gitignored `.scratch/eval/.env`, never overwritten):

   ```powershell
   .venv/Scripts/python.exe scripts/eval/init_env.py
   ```

3. Start the localhost-only stack (`127.0.0.1:3000`) and wait for `http://127.0.0.1:3000/api/public/health`:

   ```powershell
   docker compose -f scripts/eval/docker-compose.yml --env-file .scratch/eval/.env up -d
   ```

4. Log a dummy run and verify trace ingestion:

   ```powershell
   .venv/Scripts/python.exe scripts/eval/dummy_run.py --verify-langfuse
   ```

5. Tear down when done (pass `-v` to delete local Postgres/ClickHouse/MinIO/Redis volumes):

   ```powershell
   docker compose -f scripts/eval/docker-compose.yml --env-file .scratch/eval/.env down -v
   ```
