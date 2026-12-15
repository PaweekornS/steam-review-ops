# Architecture

See [requirements.md](requirements.md) for what the system must do and
[adr/](adr/) for why it is built this way.

## Overview

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/workflow-dark.svg">
  <img src="images/workflow-light.svg" width="960" alt="Workflow: each day Airflow ingests Steam reviews, verifies the counts, prepares the text and scores the champion model. If F1 is under 0.70 or drift over 0.4 it trains five models, and the best replaces the champion only if it scores higher. FastAPI serves the champion to the Next.js app and sends metrics to Grafana.">
</picture>

Airflow, MLflow, Prometheus and Grafana run on one machine: your laptop in dev, a VM in the
cloud. The API and the web app are compose services in dev and Cloud Run services in the cloud.
Data sits under one root (`data/lake` or `gs://<bucket>/data`) as `raw/`, `prepared/` and
`reports/`, partitioned by date, plus `serving/`, the release the API reads. The API never calls
MLflow, so the site stays up when the VM is off (ADR 0012).

## Components

| Component | Tech | Runs in dev | Runs in cloud |
|---|---|---|---|
| Orchestrator | Airflow 3.4 (LocalExecutor) | docker compose | docker compose on GCE VM |
| Tracking/registry | MLflow, Postgres backend | docker compose | same VM |
| Storage | fsspec paths (`file://` / `gs://`) | `data/lake` (bind mount) | GCS bucket |
| Serving | FastAPI + prometheus-client | docker compose | Cloud Run, 0 or 1 instance |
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
  completeness.py      stored counts per game and day vs Steam's own totals
  features.py          text cleaning + prepare
  train.py             shared features, five candidates, evaluate, log to MLflow
  registry.py          champion/challenger compare + promote
  monitor.py           champion F1 + Evidently drift, retrain decision
  pipeline.py          steps shared by the DAG and bootstrap (ingest, prepare, train)
  bootstrap.py         one-shot: fetch recent days, train first champion
  overview.py          lake + monitoring summary for the dashboard
  publish.py           write the serving release: models, versions, overview
  serving.py           read the serving release
  api.py               FastAPI service
dags/                  thin Airflow DAG files calling src/
web/                   Next.js app + Dockerfile
docker/                Dockerfiles for the Python app, Airflow and MLflow server
infra/                 prometheus.yml, grafana provisioning, GCP scripts
tests/
docker-compose.yml
```

DAG files hold orchestration only; all logic lives in `src/sentiment_ops` so it is unit-testable without Airflow.

## DAGs

`steam_daily` (one run per day, `max_active_runs=1`; tasks run in the project venv via
`@task.external_python`):

1. `ingest` — fetch the day for games that don't have it in storage yet.
2. `verify` — every game must have the day, with at least 95% of the reviews Steam counts
   (ADR 0010). Writes `reports/date=D/completeness.json`; a failure stops the run.
3. `prepare` — clean text, drop duplicates and too-short reviews, write `prepared/date=D/`.
4. `monitor` — champion macro F1 on day D (labels are known) + Evidently drift of day D vs
   the champion's training window, on text length, language, label and champion score
   (Wasserstein / Jensen-Shannon distances; p-value tests flag everything at this volume).
   Writes `reports/date=D/drift.html` and `monitoring.json`.
5. `decide` — branch: `train` if drift share > `DRIFT_THRESHOLD` or F1 < `F1_THRESHOLD`
   (or no champion), else `keep_champion`.
6. `train` — fit the five candidates (ADR 0011) on the `TRAIN_WINDOW_DAYS` before D, hold out D, register the
   best and move alias `champion` only if it beats the current champion on that holdout.
7. `publish` — runs after either branch: copy new models and write `serving/release.json`
   (ADR 0012).

`steam_backfill` (manual): `list_games` → `ingest_game` mapped per game (one at a time,
days written as the walk passes them) → `verify` → `prepare_range`. See ADR 0002 and the runbook.

## Data flow of a prediction

Next.js → `/api/predict` route → FastAPI `POST /predict {text, model_version?}` → the
champion of the published release or the requested version (loaded on first use, LRU cache
of 3) → JSON response + structured log line + Prometheus counters/histograms.
Requests re-read `serving/release.json` at most every 15 s and load a new champion when it
names one, so a retrain is served without a restart.

The dashboard reads `GET /overview` (per-day review counts and monitoring results) and
`GET /models` (registry versions with their run params and metrics), both from the release.
