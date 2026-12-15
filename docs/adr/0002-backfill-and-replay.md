# 0002 — Backfill and replay by Airflow logical date

**Status:** Accepted (2026-12-13), revised the same day after the first real backfill.

## Context

The cloud demo lives only 2–3 days. That is too little fresh data to show drift
or a retrain happening.

## Decision

Each `steam_daily` run processes exactly one day: the run's data interval start.
History is replayed with an Airflow backfill over a past range, one run at a time
(`max_active_runs=1`), because each day depends on the champion the previous day left.

Fetching is separated from replaying. The API pages newest-first, so fetching an old day
alone re-pages every newer review. A manual `steam_backfill` DAG fetches the whole range
once, with one mapped task per game, and writes `raw/date=D/app=<id>.parquet` as soon as
the walk passes each day. Daily runs then find their days in storage and skip the API.

## Consequences

- Months of drift/retrain history replay in hours.
- A crashed or retried backfill task resumes: finished game-days are kept, and
  `skip_existing` skips games whose days are all present.
- A day where the page cap ran out is not stored, and `verify` then fails the run (ADR 0010).
  A partial day would keep only its latest hours, and the language mix would shift by time
  zone, which looks like drift. The per-day cap must cover the busiest game
  (see `steam_max_pages_per_day`).
- Live days after deployment use the same `steam_daily` code path.
