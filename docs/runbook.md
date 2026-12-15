# Runbook

Commands assume the repo root. On Windows use Git Bash; prefix `docker run` volume
commands with `MSYS_NO_PATHCONV=1`.

## Local stack

```bash
cp .env.example .env        # optional; defaults work
docker compose up -d --build
```

| URL | What |
|---|---|
| http://localhost:3000 | Web demo |
| http://localhost:8000/docs | API (Swagger) |
| http://localhost:5000 | MLflow |
| http://localhost:8080 | Airflow (no login locally) |
| http://localhost:3001 | Grafana (anonymous viewer; admin/admin) |
| http://localhost:9090 | Prometheus |

The `bootstrap` service fetches 4 recent days and trains a first champion (~5 minutes) so the
demo works immediately; it skips itself once a champion exists. Follow it with
`docker compose logs -f bootstrap`.

The API serves the release in `data/lake/serving/`, written by the last task of `steam_daily`
and by `bootstrap`. It checks for a new one every 15 seconds, so a model Airflow promotes is
served without a restart. After moving the `champion` alias by hand in MLflow, publish it:
`docker compose run --rm bootstrap python -m sentiment_ops.publish`.

## Fill history and replay it (continuous training demo)

1. **Fetch history once.** In Airflow, unpause and trigger `steam_backfill` with params
   `first`, `last` (e.g. 90 days ending yesterday). One mapped task per game; each writes
   days as it goes, and a rerun skips games that already have every day (a game with a gap is
   walked again from the newest day). Rate: ~1 request/s, 1-2 h for 90 days. `last` must be
   yesterday (UTC) or earlier.
   The `verify` task then compares every game and day with Steam's own totals.
   ```bash
   docker compose exec airflow-scheduler airflow dags trigger steam_backfill \
     --conf '{"first":"2026-09-16","last":"2026-12-14","overwrite":false}'
   ```
2. **Replay day by day.** Unpause `steam_daily` and backfill it over the range, leaving the
   first `TRAIN_WINDOW_DAYS` days as the first training window:
   ```bash
   docker compose exec airflow-scheduler airflow dags unpause steam_daily
   docker compose exec airflow-scheduler airflow backfill create --dag-id steam_daily \
     --from-date 2026-09-23 --to-date 2026-12-14 --max-active-runs 1
   ```
   Runs execute in order (`max_active_runs=1`). Each run: ingest (reuses stored days) →
   verify → prepare → monitor → retrain if drift share > `DRIFT_THRESHOLD` or F1 < `F1_THRESHOLD`
   → publish.
3. **Inspect.** Drift reports: `data/lake/reports/date=D/drift.html`.
   Models and promotions: MLflow → Models → `sentiment`. Decisions per day: the `decide` task.

## Tests and lint

```bash
uv sync && uv run ruff check . && MLFLOW_DISABLE_AGENT_HINT=1 uv run pytest -q
(cd web && npm ci && npm run lint && npm run build)
```

## GCP demo

Prerequisites: `gcloud` logged in, billing enabled, Docker running.

```bash
cp infra/gcp/config.env.example infra/gcp/config.env   # set PROJECT
infra/gcp/up.sh       # bucket, registry, VM (Airflow/MLflow/Prometheus/Grafana), Cloud Run
infra/gcp/tunnel.sh   # VM UIs on localhost; nothing on the VM is public
infra/gcp/vm.sh stop  # switch the VM off; the website and API stay up (ADR 0012)
infra/gcp/vm.sh start
```

Seed data: trigger `steam_backfill` through the tunnel (step 1 above), then the replay.
To reuse local data instead, copy `data/lake/raw` and `data/lake/prepared` to the same names under
`gs://$BUCKET/data`. Leave `reports` and `serving` behind: they describe the local registry.

**Switching the VM off and on.** Pause `steam_daily` before `vm.sh stop`, when no run is active.
After `vm.sh start`, create a backfill from the first missed day to yesterday (the command in
step 2 above), then unpause, so the missed days run in order before the schedule resumes.

The manual GitHub workflow `Deploy` redeploys Cloud Run after code changes. One-time setup:
Workload Identity Federation for the repo, and repository variables `GCP_PROJECT`,
`GCP_REGION`, `GCP_WIF_PROVIDER`, `GCP_DEPLOY_SA`.

**Tear down** when finished: `infra/gcp/down.sh` (asks for the project id;
`--keep-bucket` keeps data). Check billing the next day.

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| Docker API returns 500, Airflow tasks lose the API server | Docker VM out of memory. Keep `MLFLOW_SERVER_ENABLE_JOB_EXECUTION=false`; give Docker Desktop ≥ 6 GB. |
| `PermissionError` under `/data` | App and Airflow images run as uid 50000. On Docker Desktop (Windows/macOS) bind mounts are writable by any uid; on a Linux host run `sudo chown -R 50000:0 data/lake` once. |
| `verify` fails with `IncompleteDataError` | The message and `reports/date=D/completeness.json` name the game and day. Rerun `steam_backfill` over those days with `"overwrite":true`; without it, existing files are kept. If every game fails at once, check that the histogram endpoint still answers (ADR 0010). |
| A game logs "no reviews" | The API serves stale "newest" reviews for some games; pick another app id (ADR 0001). |
| Web says "model is loading" | No release yet; wait for `bootstrap` or the first `publish` task. The API loads it within 15 s. |
