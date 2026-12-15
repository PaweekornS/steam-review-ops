# MobileSentimentOps

An end-to-end MLOps system for multilingual sentiment classification of Steam game reviews,
rebuilt from a CPE393 (MLOps) course project. It fetches real reviews every day, watches the
production model for drift, retrains when it degrades, and serves predictions with telemetry.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/workflow-dark.svg">
  <img src="docs/images/workflow-light.svg" width="960" alt="Workflow: each day Airflow ingests Steam reviews, verifies the counts, prepares the text and scores the champion model. If F1 is under 0.70 or drift over 0.4 it trains five models, and the best replaces the champion only if it scores higher. FastAPI serves the champion to the Next.js app and sends metrics to Grafana.">
</picture>

## Quick start

Requires Docker (give it at least 6 GB of memory).

```bash
docker compose up -d --build
```

Open <http://localhost:3000>. A one-shot `bootstrap` job fetches the last 4 days of reviews and
trains a first model (about 5 minutes); until then the page says the model is loading.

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

- **Labels are free:** each Steam review says whether its author recommends the game.
- **Data is checked:** a day with missing reviews stops the run before it reaches the model.
- **Retraining is earned:** only drift or a low F1 triggers it, and a new model must beat the
  current one on the same day's reviews.
- **Any language:** character and word n-grams cover Thai, Chinese or Russian without a GPU.

Details are in [architecture](docs/architecture.md) and the [decision records](docs/adr/).

## Repository

| Path | Contents |
| --- | --- |
| `src/sentiment_ops/` | Python library: Steam client, storage, features, training, registry, monitoring, publishing, API |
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
