# GCP Live Demo Verification (2026-12-19 – 2026-12-21)

End-to-end deployment verification of **MobileSentimentOps** on Google Cloud Platform (`asia-southeast1`), run continuously for ~3 days to validate automated daily ingestion, verification, drift monitoring, retraining, promotion, and serving.

## Deployment Summary

| Component | Location | Role |
| --- | --- | --- |
| `sentiment-web` | Cloud Run (`asia-southeast1`) | Public Next.js frontend |
| `sentiment-api` | Cloud Run (`asia-southeast1`) | FastAPI serving endpoint (max 1 instance) |
| `sentiment-ops-vm` | Compute Engine `e2-standard-2` (`asia-southeast1-b`) | Airflow, MLflow, Postgres, Prometheus, Grafana (SSH tunnel only) |
| Cloud Storage | `<project>-sentiment-ops` | Raw/prepared reviews, monitoring reports, serving artifacts |

### Verification Highlights

- **Automated daily runs (`steam_daily`):** 3 consecutive scheduled runs (`00:00 UTC` / `07:00 ICT`) succeeded end-to-end without manual intervention (~3 minutes per run):
  - `scheduled__2026-12-19T00:00:00+00:00` — `success` (`00:00:01`–`00:02:59 UTC`)
  - `scheduled__2026-12-20T00:00:00+00:00` — `success` (`00:00:00`–`00:03:18 UTC`)
  - `scheduled__2026-12-21T00:00:00+00:00` — `success` (`00:00:02`–`00:03:06 UTC`)
- **Backfill (`2026-12-01` – `2026-12-17`):** 16/17 runs succeeded; `backfill__2026-12-16` (`2026-12-15`) failed once during the initial replay (report partition for `2026-12-15` is present in GCS).
- **Model promotion:** Automatically retrained and promoted from `v1` to `v6` (`logreg`, holdout macro F1 `0.8183`).
- **Stability & resources (after 2+ days uptime):** All 8 containers healthy/up with zero restarts; RAM `3.3Gi / 7.8Gi` (4.4Gi available); Disk `19G / 40G` (51% used).
- **Security:** Internal service ports (`8080`, `5000`, `3001`, `9090`) were kept private behind SSH tunneling.

---

## Screenshots

### Web Demo (Cloud Run)

#### Overview
Shows 384,503 reviews in the lake (95 days, Sep 16 – Dec 20), champion macro F1 `0.818` (`v6`), 5 retrains triggered out of 18 monitored days, latest drift share `0.250`, reviews by game, and recent monitoring decisions.

![Web overview dashboard](images/portfolio/01-web-overview.png)

#### Models
Displays the active champion (`v6`, trained on 20,822 reviews from Dec 6 – Dec 12, evaluated on held-out Dec 13) alongside the version comparison table (`v1`–`v6`).

![Web models comparison page](images/portfolio/02-web-models.png)

#### Try a Review
Live prediction against the Cloud Run FastAPI service (`v6`, champion).

![Web try a review prediction](images/portfolio/03-web-try-review.png)

---

### Orchestration — Airflow

`steam_daily` DAG grid view showing consecutive green runs including the automated scheduled runs on Dec 19, Dec 20, and Dec 21.

![Airflow steam_daily grid view](images/portfolio/04-airflow-steam-daily-grid.png)

---

### Model Registry — MLflow

#### Registered Models
The `sentiment` registered model with `@champion` pointing to `Version 6`.

![MLflow registered models](images/portfolio/05-mlflow-registered-models.png)

#### Model Versions (`v1`–`v6`)
Version history with `model_type`, `holdout_macro_f1`, training window, and holdout day tags.

![MLflow sentiment model versions](images/portfolio/06-mlflow-sentiment-versions.png)

---

### Monitoring — Grafana & Prometheus

#### Grafana Serving Dashboard
Model loaded (`ready`), `0.0%` 5xx error rate, `9.766 ms` p95 latency on `/predict`, and active champion `v6`.

![Grafana serving dashboard](images/portfolio/07-grafana-serving-dashboard.png)

#### Prometheus Targets
`sentiment-api` target `UP` (`1 / 1`), scraping `/metrics` from Cloud Run.

![Prometheus targets page](images/portfolio/08-prometheus-targets.png)
