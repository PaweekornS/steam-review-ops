# 0008 — Next.js frontend instead of Streamlit

**Status:** Accepted (2026-12-13). Supersedes the Streamlit part of FR-16. The scope has since
grown to an overview dashboard and a model versions page; FR-16 has the current list.

## Context

The demo UI should use a production frontend stack, not a data-science prototyping tool.

## Decision

Next.js (App Router, TypeScript) + Tailwind CSS, built as a standalone Node image.
The browser calls the FastAPI service through a Next.js route handler (`/api/predict`)
so the API URL stays server-side and CORS is not needed.

## Consequences

- One more toolchain (Node) in CI and Docker.
- Same scope as before: predict box with confidence, champion model info.
