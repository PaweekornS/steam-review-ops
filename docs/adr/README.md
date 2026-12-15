# Architecture Decision Records

| # | Decision | Status |
|---|---|---|
| [0001](0001-steam-reviews-as-data-source.md) | Steam reviews API as the data source | Accepted |
| [0002](0002-backfill-and-replay.md) | Backfill and replay by Airflow logical date | Accepted |
| [0003](0003-classical-multilingual-model.md) | Classical TF-IDF char n-gram models | Accepted |
| [0004](0004-monitoring-triggered-retraining.md) | Retrain on drift or F1 drop, champion/challenger promotion | Accepted |
| [0005](0005-local-first-short-lived-gcp.md) | Local-first, short-lived GCP deployment on one VM + Cloud Run | Accepted, changed by 0012 |
| [0006](0006-prometheus-scraping-single-cloud-run-instance.md) | Prometheus scrapes a single fixed Cloud Run instance | Accepted, changed by 0012 |
| [0007](0007-manual-deploy-ci.md) | CI on every push, manual deploy | Accepted |
| [0008](0008-nextjs-frontend.md) | Next.js frontend instead of Streamlit | Accepted |
| [0009](0009-sentiment-palette-and-themes.md) | Blue/orange sentiment colours, light and dark themes | Accepted |
| [0010](0010-fetch-all-purchases-and-verify-completeness.md) | Fetch all purchase types, verify counts against Steam | Accepted |
| [0011](0011-five-candidate-classifiers.md) | Five candidate classifiers on shared char + word features | Accepted |
| [0012](0012-serve-from-a-published-release.md) | API serves a release published to storage; Cloud Run scales to zero | Accepted |

New ADR: copy the format of an existing one, next number, add a row here.
