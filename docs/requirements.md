# Requirements

## Goal

Rebuild the CPE393 MLOps final project as a solo, end-to-end ML system:
data pipeline → data prep → training → telemetry → deployment, with
continuous training driven by monitoring.

It is a portfolio/learning project. It runs locally during development, then
on GCP for a 2–3 day live run; after that the VM is switched off and the website can stay up. Model accuracy is
secondary; realistic production behaviour is the point.

## Task

Binary sentiment classification of Steam game reviews.
Label: `voted_up` (true = recommended = positive). Multilingual input.

## Functional requirements

### Data pipeline (Airflow)
- FR-1 Fetch reviews for a configured list of 5–10 popular Steam games (`app_id`s in config).
- FR-2 Fetch all languages and all purchase types (ADR 0010).
- FR-3 One DAG run = one day of data, keyed by Airflow `logical_date`. A run only
  keeps reviews whose `timestamp_created` falls in that day.
- FR-4 Backfill: an Airflow backfill of the daily DAG over a past date range must
  reproduce history day by day (replay), reading days fetched once by a backfill DAG (ADR 0002). Re-running a day overwrites that day's
  partition (idempotent).
- FR-5 Validate each batch with a schema (Pandera) before it is stored. Failure stops the run.
- FR-5a After ingest, compare stored counts per game and day with Steam's own totals; a missing
  or short game-day stops the run before prepare and train (ADR 0010).
- FR-6 Store raw and prepared data partitioned by date (`.../date=YYYY-MM-DD/`),
  locally in dev and in GCS in the cloud, through one storage abstraction.

### Training and continuous training
- FR-7 Classical models only (TF-IDF char + word n-grams; the candidates are listed in ADR 0011), CPU-trainable.
- FR-8 Every training run is tracked in MLflow (params, metrics, artifacts, model).
- FR-9 Each daily run evaluates the current `champion` on the new labelled day
  and runs an Evidently drift check against the reference window.
- FR-10 Retrain when drift exceeds a threshold OR champion F1 drops below a threshold.
- FR-11 A retrained model (challenger) is promoted to `champion` only if it beats
  the champion on the same holdout set.
- FR-12 Drift reports (HTML) and daily metrics are saved as artifacts.

### Serving
- FR-13 FastAPI service: `POST /predict`, `GET /health`, `GET /model-info`, `GET /models`, `GET /overview`, `GET /metrics` (Prometheus).
- FR-14 Service loads the published champion at startup and reloads it when a new release names another; a request may name any other registered version. It works while MLflow is off (ADR 0012).
- FR-15 Each prediction is logged as structured JSON (input length, language if known, label, score, model version, latency).
- FR-16 Next.js web app (ADR 0008, 0009), light and dark: an overview dashboard (`/`: reviews per day and game, champion F1 and drift per monitored day, retrain decisions); a model versions page (`/models`: training data size, holdout metrics, which is champion); and a predict page where the user can pick any registered version, defaulting to the champion.

### Telemetry
- FR-17 Prometheus scrapes `/metrics`; Grafana dashboard shows request rate, latency percentiles, error rate, prediction label mix.

### CI/CD
- FR-18 GitHub Actions on every push: lint, pytest, web lint and build, docker builds.
- FR-19 Deploy to Cloud Run is a manual `workflow_dispatch` job.

## Non-functional requirements
- NFR-1 Whole stack starts locally with one `docker compose up`.
- NFR-2 Same code runs local and cloud; differences only via env/config.
- NFR-3 Low cost: one VM, on only when needed; Cloud Run scales to zero; GCS (ADR 0012).
- NFR-4 Respect Steam API: sequential requests, small delay, retry with backoff.
- NFR-5 No secrets in git; `.env.example` documents every variable.
- NFR-6 Store no reviewer personal data beyond what is needed (drop author id/name).

## Out of scope
- Deep learning / GPUs, Cloud Composer, autoscaling serving, auth on the API,
  human labelling, a product-grade UI.
