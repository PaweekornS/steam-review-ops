# Build plan

Order favours a playable prototype first (`docker compose up` → open the web page →
type a review → get a prediction), then the full continuous-training loop.

| # | Milestone | Done when | Status |
|---|---|---|---|
| M1 | Data library: config, Steam client, storage, schema | unit tests pass; live fetch of one day works | done |
| M2 | Training: features, train/eval, MLflow logging, register + alias `champion` | `python -m sentiment_ops.bootstrap` fetches N recent days and registers a champion | done |
| M3 | FastAPI: `/predict`, `/health`, `/model-info`, `/metrics`, JSON prediction logs | tests with a tiny model pass; works against MLflow champion | done |
| M4 | Next.js web: predict box, confidence, model info card | `npm run build` passes; page works against the API | done |
| M5 | docker compose: postgres, mlflow, bootstrap (one-shot), api, web, prometheus, grafana | **playable prototype**: one command, page at localhost:3000 | done |
| M6 | Airflow: daily DAG (fetch → validate → store → prep → eval/drift → branch → train → promote → report), backfill replay | a replay of ~2 weeks runs green and shows at least one retrain decision | done: 2026-12-01..14 replayed green, 6 retrains, 5 promotions |
| M7 | GitHub Actions: ruff, pytest, web build, docker builds; manual deploy workflow | workflows lint-clean (actionlint) | done |
| M8 | GCP scripts: provision VM/bucket/Artifact Registry/Cloud Run, VM on/off, teardown | scripts reviewed; run only when the user decides | scripts written + shellchecked; not run (needs your GCP project) |

Git actions only on the user's instruction (see CLAUDE.md).
