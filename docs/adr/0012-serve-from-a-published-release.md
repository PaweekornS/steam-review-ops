# 0012 — Serve from a published release, scale to zero

**Status:** Accepted (2026-12-15). Changes ADR 0005 (how long the demo runs) and ADR 0006
(`min-instances`).

## Context

The API loaded models from the MLflow registry, which runs on the VM. So the website only worked
while the VM was on, and a background thread that watched the `champion` alias needed CPU
between requests, which meant one Cloud Run instance billed around the clock. VM and API
together came to an estimated 5 USD a day, too much to leave a portfolio site online.

## Decision

- `steam_daily` ends with a `publish` task. It writes `<data_root>/serving/`: a copy of every
  registered model and one `release.json` with the version list, the champion and the dashboard
  overview.
- The API reads only that directory, locally and in the cloud. MLflow stays the source of truth
  for experiments, versions and the champion alias.
- The API re-reads `release.json` during requests, at most every 15 seconds. It has no
  background thread.
- Cloud Run runs the API with `min-instances=0`, `max-instances=1` and request-based billing.
- `infra/gcp/vm.sh stop|start` switches the VM off and on. The site stays up without it.

## Consequences

- With the VM off the estimated cost is a few US cents a day, mostly disk. With it on, about 2 USD.
- The first visitor after a quiet period waits for the API to start and load the champion: 7-9 s
  measured locally with 1 CPU, against a GCS emulator.
- While the VM is off nothing is ingested, monitored or retrained, and Prometheus has a gap. API
  counters restart at zero with each new instance, which Prometheus `rate()` handles.
- While the VM is on, its scrapes every 15 seconds keep the API instance warm.
- Moving the champion alias by hand in MLflow has no effect until the next `publish`
  (`python -m sentiment_ops.publish`).
- Models are stored twice, 9-17 MB each for the linear ones.
- Rejected: falling back to the copy only when MLflow is unreachable. Two load paths to test, and
  the rarely used one would be the one visitors depend on.
