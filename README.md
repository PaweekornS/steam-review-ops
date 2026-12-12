# MobileSentimentOps

An end-to-end MLOps system for multilingual sentiment classification of Steam game reviews,
rebuilt from a CPE393 (MLOps) course project. It fetches real reviews every day, watches the
production model for drift, retrains when it degrades, and serves predictions with telemetry.

```text
Steam Web API ─► Airflow ─► GCS/local parquet ─► Evidently drift + F1 ─► retrain? ─► MLflow registry
                                                                                        │ @champion
                         Next.js ─► FastAPI (/predict, /metrics) ◄──────────────────────┘
                                         │
                                Prometheus ─► Grafana
```

## Quick start

Requires Docker (give it at least 6 GB of memory).

```bash
docker compose up -d --build
```

Open <http://localhost:3000>. A one-shot `bootstrap` job fetches the last 4 days of reviews and
trains a first model (about 3 minutes); until then the page says the model is loading.

| Service | URL |
| --- | --- |
| Web demo | <http://localhost:3000> |
| API docs | <http://localhost:8000/docs> |
| MLflow | <http://localhost:5000> |
| Airflow | <http://localhost:8080> |
| Grafana | <http://localhost:3001> |

To see continuous training, backfill a few months of history and replay it day by day:
see [docs/runbook.md](docs/runbook.md).

## How it works

- **Data:** Labels come free: a Steam review's "recommended" flag. Eight games, all
  languages. A backfill DAG fetches history once, one walk per game, writing each day as it
  goes so it can resume.
- **Daily DAG:** ingest → prepare → monitor → branch. Monitoring scores the production model
  on the new day (labels are known) and runs Evidently drift on text length, language mix,
  label and model score against the model's training window. Drift share over 0.4 or macro F1
  under 0.70 triggers a retrain.
- **Training:** TF-IDF character n-grams (works for Thai, Chinese, Russian…) with logistic
  regression and XGBoost. The best candidate is registered in MLflow and becomes `@champion`
  only if it beats the current one on the same holdout day.
- **Serving:** FastAPI loads `@champion`, logs each prediction as JSON and exposes Prometheus
  metrics. Grafana has a provisioned dashboard (traffic, latency, errors, label mix,
  confidence). The Next.js app calls the API through a server route.
- **Cloud:** scripts in `infra/gcp/` bring up a VM (Airflow, MLflow, Prometheus, Grafana) plus
  Cloud Run (API, web) for a few days, then tear everything down.

## Repository

| Path | Contents |
| --- | --- |
| `src/sentiment_ops/` | Python library: Steam client, storage, features, training, registry, monitoring, API |
| `dags/` | Airflow DAGs (orchestration only) |
| `web/` | Next.js frontend |
| `docker/`, `docker-compose*.yml` | Images and local / GCP stacks |
| `infra/` | Prometheus, Grafana provisioning, GCP scripts |
| `docs/` | [Requirements](docs/requirements.md), [architecture](docs/architecture.md), [decisions (ADRs)](docs/adr/), [runbook](docs/runbook.md) |

## Development

```bash
uv sync
uv run ruff check . && MLFLOW_DISABLE_AGENT_HINT=1 uv run pytest -q
cd web && npm ci && npm run lint && npm run build
```

CI runs the same checks plus Docker builds on every push. Deploying to Cloud Run is a manual
workflow.
