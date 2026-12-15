"""One-shot setup: fetch recent days, prepare them, train and register a first champion.

Used by `docker compose` so the stack is playable before Airflow has replayed anything.
Safe to rerun: existing raw partitions are reused and a challenger is promoted only if better.
"""

import argparse
import logging
from datetime import UTC, datetime, timedelta

from sentiment_ops.completeness import verify_days
from sentiment_ops.config import get_settings
from sentiment_ops.pipeline import days_between, ingest, prepare_days, train_on_window
from sentiment_ops.publish import publish
from sentiment_ops.registry import load_champion


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    p = argparse.ArgumentParser()
    p.add_argument("--days", type=int, default=None, help="days to fetch, ending yesterday")
    p.add_argument("--skip-if-champion", action="store_true")
    args = p.parse_args()

    s = get_settings()
    if args.skip_if_champion and load_champion() is not None:
        logging.info("champion exists, only publishing it")
        publish(s)
        return

    n = args.days or s.train_window_days + 1
    last = datetime.now(UTC).date() - timedelta(days=1)  # today is incomplete
    first = last - timedelta(days=n - 1)
    counts = ingest(s, first, last, skip_existing=True)
    logging.info("fetched: %s", {d.isoformat(): c for d, c in counts.items()})
    verify_days(s, days_between(first, last))
    prepare_days(s, days_between(first, last))
    decision = train_on_window(s, last)
    logging.info("version %s promoted=%s (challenger %.3f vs champion %s)",
                 decision.version, decision.promoted, decision.challenger_f1, decision.champion_f1)
    publish(s)


if __name__ == "__main__":
    main()
