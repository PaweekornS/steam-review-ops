# 0004 — Retrain on drift or F1 drop, with champion/challenger promotion

**Status:** Accepted (2026-12-13); the last consequence was revised on 2026-12-14

## Context

The course's core idea is continuous training (CT). Retraining every day hides
the role of monitoring; manual retraining is not CT.

## Decision

Daily: evaluate champion F1 on the new labelled day and run Evidently drift
against the champion's training data. Retrain if drift share > `DRIFT_THRESHOLD`
or macro F1 < `F1_THRESHOLD` (both env-configurable). The challenger is promoted to
MLflow alias `champion` only if its macro F1 on a shared holdout beats the champion's.
No champion yet → train and promote.

## Consequences

- The DAG has a visible branch; history of decisions is in MLflow and reports.
- Thresholds need tuning so replay produces some, but not daily, retrains.
- (Changed by ADR 0012: serving now follows the published release.) Serving checks the `champion` alias every 15 seconds and reloads when it moves. (At first a
  new champion needed a restart.)
