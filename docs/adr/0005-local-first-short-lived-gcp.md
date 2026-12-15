# 0005 — Local-first, short-lived GCP deployment

**Status:** Accepted (2026-12-13). [0012](0012-serve-from-a-published-release.md) lets the
website stay online after the VM is switched off.

## Context

Solo project, small budget. Cloud Composer costs ~$300+/month. The author knows
Cloud Run and GCS.

## Decision

Develop everything with one `docker compose` locally. For the demo, run the same
compose (Airflow, MLflow + Postgres, Prometheus, Grafana) on one GCE VM, store data
and artifacts in GCS, serve FastAPI and the Next.js frontend on Cloud Run. Run 2–3 days, then
tear down with a script.

## Consequences

- Same code everywhere; storage switches via `file://` vs `gs://` paths.
- Provisioning and teardown must be scripted (`infra/gcp/`) so it is repeatable and nothing is left billing.
- No HA; acceptable for a demo.
