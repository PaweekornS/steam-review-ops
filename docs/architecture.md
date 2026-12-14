# Architecture

See [requirements.md](requirements.md) for what the system must do and
[adr/](adr/) for why it is built this way.

## Overview

```
                 ┌──────────────────────── VM (dev: your laptop) ────────────────────────┐
 Steam API ──►   │ Airflow: daily DAG (one run per logical_date)                          │
                 │   fetch → validate → store raw → prep → ┬─ evaluate champion (F1)       │
                 │                                         └─ drift check (Evidently)      │
                 │                    branch: drift or F1 drop? ─► train → compare → promote│
                 │                                                                         │
                 │ MLflow server (tracking + registry, alias "champion")                   │
                 │ Prometheus ──scrape /metrics──┐   Grafana (dashboards)                  │
                 └──────────────────────────────┼────────────────────────────────────────┘
                                                │
 Storage: ./data (dev) | gs://<bucket> (cloud)  │   raw/, prepared/, reports/, mlflow artifacts
                                                ▼
                 Cloud Run (dev: compose service): FastAPI (min=max=1)  ◄── Next.js demo
```

## Components

| Component | Tech | Runs in dev | Runs in cloud |
|---|---|---|---|
| Orchestrator | Airflow 2.x (LocalExecutor) | docker compose | docker compose on GCE VM |
| Tracking/registry | MLflow, Postgres backend | docker compose | same VM |
| Storage | fsspec paths (`file://` / `gs://`) | `./data` volume | GCS bucket |
| Serving | FastAPI + prometheus-client | docker compose | Cloud Run, 1 instance |
| Demo UI | Next.js | docker compose | Cloud Run |
| Metrics | Prometheus + Grafana | docker compose | same VM |
| CI/CD | GitHub Actions | — | builds to Artifact Registry, manual deploy |

## Code layout

```
src/sentiment_ops/     shared library, importable by DAGs, API and tests
  config.py            settings from env (pydantic-settings)
  storage.py           fsspec read/write of date partitions
  steam.py             Steam reviews client (cursor paging, retry)
  schema.py            Pandera schemas
  features.py          text cleaning + prepare
  train.py             candidate pipelines, evaluate, log to MLflow
  registry.py          champion/challenger compare + promote
  pipeline.py          steps shared by the DAG and bootstrap (ingest, prepare, train)
  bootstrap.py         one-shot: fetch recent days, train first champion
  overview.py          read-only lake + monitoring summary for the dashboard
  api.py               FastAPI service
dags/                  thin Airflow DAG files calling src/
web/                   Next.js app + Dockerfile
docker/                Dockerfiles for the Python app and MLflow server
infra/                 prometheus.yml, grafana provisioning, GCP scripts
tests/
docker-compose.yml
```

DAG files hold orchestration only; all logic lives in `src/sentiment_ops` so it is unit-testable without Airflow.

## DAGs

`steam_daily` (one run per day, `max_active_runs=1`; tasks run in the project venv via
`@task.external_python`):

1. `ingest` — fetch the day for games that don't have it in storage yet.
2. `prepare` — clean text, drop duplicates and too-short reviews, write `prepared/date=D/`.
3. `monitor` — champion macro F1 on day D (labels are known) + Evidently drift of day D vs
   the champion's training window, on text length, language, label and champion score
   (Wasserstein / Jensen-Shannon distances; p-value tests flag everything at this volume).
   Writes `reports/date=D/drift.html` and `monitoring.json`.
4. `decide` — branch: `train` if drift share > `DRIFT_THRESHOLD` or F1 < `F1_THRESHOLD`
   (or no champion), else `keep_champion`.
5. `train` — fit candidates on the `TRAIN_WINDOW_DAYS` before D, hold out D, register the
   best and move alias `champion` only if it beats the current champion on that holdout.

`steam_backfill` (manual): `list_games` → `ingest_game` mapped per game (one at a time,
days written as the walk passes them) → `prepare_range`. See ADR 0002 and the runbook.

## Data flow of a prediction

Next.js → `/api/predict` route → FastAPI `POST /predict {text, model_version?}` → the
champion (from `models:/sentiment@champion`) or the requested version (loaded on first use,
LRU cache of 3) → JSON response + structured log line + Prometheus counters/histograms.
A background thread checks the `champion` alias every 15 s and reloads when it moves, so a
retrain is served without a restart.

The dashboard reads `GET /overview` (per-day review counts and `monitoring.json`, cached
60 s) and `GET /models` (registry versions with their run params and metrics, cached 15 s).
