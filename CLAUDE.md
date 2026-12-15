# CLAUDE.md

Solo rebuild of a CPE393 MLOps course project: Steam review sentiment, end-to-end
(Airflow → MLflow/Evidently → FastAPI on Cloud Run, Prometheus/Grafana).

Read before working:
- [docs/requirements.md](docs/requirements.md) — what to build (FR-/NFR- ids)
- [docs/architecture.md](docs/architecture.md) — components, code layout, DAG steps
- [docs/adr/](docs/adr/) — decisions; do not reverse one silently, write a new ADR

## Rules
- Talk to the user in Thai. Code, comments, docs and commit messages in English.
- Ask before every git action that changes the repo or a remote.
- Logic goes in `src/sentiment_ops/`; DAG files and API routes stay thin.
- Same code local and cloud: config via env (`.env.example` lists every variable), paths via fsspec.
- Every DAG task is idempotent for its `logical_date`.
- Never commit secrets, GCP keys or downloaded data.
- Classical models only (ADR 0003). No GPU dependencies.
- Update docs/ when behaviour or a decision changes.

## Commands
- `uv sync` then `uv run pytest -q` and `uv run ruff check .` (set `MLFLOW_DISABLE_AGENT_HINT=1` to quiet MLflow)
- `cd web && npm run lint && npm run build`
- `docker compose up -d --build` (web :3000, API :8000, MLflow :5000, Prometheus :9090, Grafana :3001)
- `docker compose logs -f bootstrap` to follow the first training run

## Gotchas
- Steam: old `appreviews` endpoint is dead; see ADR 0001 for the new params.
- MLflow 3 saves sklearn models with skops: types it does not trust must be listed in `train.TRUSTED_TYPES`, and `skops` must be installed where models load. Numpy scalars inside a dict become one file each, so `fit_features` converts the TF-IDF vocabulary to plain ints.
- `mlflow-skinny` is the runtime client; full `mlflow` is dev-only (tests use sqlite).
- Evidently 0.7 needs pandas < 3.
- Next.js 16 with `cacheComponents`: data is dynamic by default; read bundled docs in `web/node_modules/next/dist/docs` before using new APIs.

## Status
Planning done 2026-12-13. Legacy files (`scripts/model_dev.py`, `data/mobile-reviews.csv`)
are retired per ADR 0001; old serving/compose code is in git history at `a28fc5a` for reference.
Progress: see [docs/plan.md](docs/plan.md).
