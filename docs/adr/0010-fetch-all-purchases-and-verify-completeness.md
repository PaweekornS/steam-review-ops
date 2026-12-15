# 0010 — Fetch all purchase types and verify completeness

**Status:** Accepted (2026-12-15)

## Context

The first 90-day backfill ran green but was missing reviews. Nothing compared what we stored
with what Steam has; the only checks were the schema and log warnings.

We compared it with `store.steampowered.com/appreviewhistogram/<appid>`, the data behind the
review graph on each store page. Over 2026-11-16..12-14, six games had 98–100% of Steam's
total, Counter-Strike 2 had 75.5% and Path of Exile 2 had 49.9%.

`GetAppReviews` returns only reviews by people who bought the game on Steam unless
`purchase_type=1` is sent. For Path of Exile 2 on 2026-12-13 the default gives 811 reviews and
`purchase_type=1` gives 2,573; Steam's histogram says 2,590. The values we observed are
`0`, `3` and unset = Steam purchases, `1` = all, `2` = all other reviews.

## Decision

- Always send `purchase_type=1`.
- After ingest, a `verify` task compares every game and day with the histogram and fails the
  run, before anything is prepared or trained, when a file is missing or a count is below 95%
  of Steam's and short by more than 5 reviews (`COMPLETENESS_MIN_RATIO`, `COMPLETENESS_SLACK`).
- Ingest refuses a day that is not over in UTC, and does not store a day the walk stopped
  inside. A stored file is skipped by later runs, so it must be complete.

## Consequences

- The histogram does not count the same reviews for every game. For Counter-Strike 2 and Path
  of Exile 2 it counts all of them (we store 98-99%). For the other six it matches Steam
  purchases only, so we store more than it says (109% for Battlefield 2042, 159% for
  Helldivers 2). For those six `verify` catches missing days and large losses, but not a loss
  smaller than that surplus.
- Steam publishes daily totals for about 30 days and monthly totals before that. Older days
  are checked for presence, and through their month when the range covers all of it. Days with
  no total are reported as `unverified`, not as passed.
- 1–3% is normally missing. We have not established why; deleted reviews are a likely part.
- `verify` depends on an undocumented store endpoint. If Steam changes it, the task fails
  instead of passing unchecked data.
- The API reports `steam_purchase=true` for every review, even with `purchase_type=2`, so the
  stored column cannot be used to separate the two groups.
