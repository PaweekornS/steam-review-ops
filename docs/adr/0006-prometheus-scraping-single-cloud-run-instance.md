# 0006 — Prometheus scrapes a single fixed Cloud Run instance

**Status:** Accepted (2026-12-13). [0012](0012-serve-from-a-published-release.md) changes
`min-instances` to 0; `max-instances=1` stands.

## Context

Prometheus + Grafana was chosen for serving telemetry. Prometheus pulls metrics;
Cloud Run instances scale to zero and are not individually addressable, so a scrape
can hit any instance or none.

## Decision

Deploy the API with `min-instances=1, max-instances=1`. Prometheus on the VM
scrapes the service URL `/metrics` over HTTPS.

## Consequences

- Metrics are consistent because there is only one instance.
- Costs a few dollars over the demo; no autoscaling. Acceptable.
- Alternatives rejected: Managed Prometheus (setup cost), API on the VM (drops Cloud Run).
