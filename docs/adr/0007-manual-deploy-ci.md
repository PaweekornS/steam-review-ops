# 0007 — CI on every push, manual deploy

**Status:** Accepted (2026-12-13)

## Context

GCP resources exist only during the demo. An auto-deploy on push would fail
forever after teardown.

## Decision

GitHub Actions: lint (ruff), pytest, docker build on every push and PR. A separate
`workflow_dispatch` workflow builds, pushes to Artifact Registry and deploys to Cloud Run.

## Consequences

- CI stays green after the cloud is gone.
- Deploy is one click but not continuous deployment in the strict sense.
