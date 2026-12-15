# 0001 — Steam reviews API as the data source

**Status:** Accepted (2026-12-13); the request also needs `purchase_type=1`, see ADR 0010

## Context

The original project used a Kaggle mobile-reviews CSV (50k rows) whose review
texts are almost all duplicates of a handful of templates. Kaggle datasets are
also static, so a scheduled fetch DAG would download the same file every day and
drift monitoring would have nothing to detect.

## Decision

Use the Steam Web API reviews endpoint, no key needed
(`https://api.steampowered.com/IUserReviewsService/GetAppReviews/v1/?appid=<id>&filter=1&languages[0]=all&num_per_page=100&cursor=*`)
for 5–10 popular games configured by `app_id`. Label = `voted_up`. All languages.

Verified 2026-12-13: Valve retired the old `store.steampowered.com/appreviews`
endpoint on 2026-10-22 (it now 302-redirects to the store homepage). On the new one,
`filter` is an integer enum (`1` = newest first; `0` = "helpful" within a 30-day window),
and languages are an array: `languages[0]=all`. Old string values are silently ignored.
Paging uses the returned `cursor`.

## Consequences

- Real, continuously arriving, labelled data; no labelling work.
- Natural drift (patches, sales, review bombs) for Evidently to show.
- Labels are imbalanced (mostly positive): use class weights and macro F1.
- Must page politely (delay + backoff) and handle API changes.
- The old `data/mobile-reviews.csv` and `scripts/model_dev.py` are retired.
