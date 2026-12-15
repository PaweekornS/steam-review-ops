"""Steam reviews client (IUserReviewsService/GetAppReviews, see ADR 0001)."""

import random
import time
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

import pandas as pd
import requests
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

URL = "https://api.steampowered.com/IUserReviewsService/GetAppReviews/v1/"
HISTOGRAM_URL = "https://store.steampowered.com/appreviewhistogram/{app_id}"
FILTER_RECENT = 1
# 1 = every review. The default returns only buyers on Steam, which silently loses most
# reviews of games sold or given away elsewhere (ADR 0010).
PURCHASE_TYPE_ALL = 1
PAGE_SIZE = 100

COLUMNS = [
    "review_id", "app_id", "language", "review", "voted_up",
    "timestamp_created", "playtime_at_review", "steam_purchase", "received_for_free",
]


@dataclass(frozen=True)
class Histogram:
    """Review totals from Steam's store page graph. Monthly keys are the 1st of the month."""

    daily: dict[date, int]
    monthly: dict[date, int]


class SteamClient:
    def __init__(self, session: requests.Session | None = None, delay_s: float = 1.0):
        self.session = session or requests.Session()
        self.delay_s = delay_s
        self._last_request = 0.0

    def _throttle(self) -> None:
        """Keep at least `delay_s` (+ up to 30% jitter) between any two requests,
        across pages, games and retries, so we never burst the API."""
        wait = self.delay_s * random.uniform(1.0, 1.3) - (time.monotonic() - self._last_request)
        if wait > 0:
            time.sleep(wait)
        self._last_request = time.monotonic()

    @retry(
        retry=retry_if_exception_type(requests.RequestException),
        # Generous: a long backfill must survive DNS blips and short rate limiting.
        wait=wait_exponential(multiplier=2, max=120),
        stop=stop_after_attempt(10),
        reraise=True,
    )
    def _get(self, url: str, params: dict) -> dict:
        self._throttle()
        resp = self.session.get(url, params=params, timeout=30)
        resp.raise_for_status()
        return resp.json()

    def _page(self, app_id: int, cursor: str) -> dict:
        return self._get(URL, {
            "appid": app_id,
            "filter": FILTER_RECENT,
            "purchase_type": PURCHASE_TYPE_ALL,
            "languages[0]": "all",
            "num_per_page": PAGE_SIZE,
            "cursor": cursor,
        })["response"]

    def histogram(self, app_id: int) -> Histogram:
        """Steam's own totals: per day for about 30 days, per month for older games."""
        res = self._get(HISTOGRAM_URL.format(app_id=app_id),
                        {"l": "english", "review_score_preference": 0})["results"]

        def totals(rows: list[dict]) -> dict[date, int]:
            return {datetime.fromtimestamp(r["date"], UTC).date():
                    r["recommendations_up"] + r["recommendations_down"] for r in rows}

        monthly = totals(res["rollups"]) if res.get("rollup_type") == "month" else {}
        return Histogram(daily=totals(res.get("recent", [])), monthly=monthly)

    def iter_newest_first(self, app_id: int, max_pages: int) -> Iterator[dict]:
        cursor = "*"
        for _ in range(max_pages):
            page = self._page(app_id, cursor)
            reviews = page.get("reviews", [])
            yield from reviews
            next_cursor = page.get("cursor")
            if not reviews or not next_cursor or next_cursor == cursor:
                return
            cursor = next_cursor

    def iter_days(self, app_id: int, first: date, last: date,
                  max_pages: int) -> Iterator[tuple[date, pd.DataFrame]]:
        """Yield (day, reviews) for each day in [first, last], newest day first, as soon as
        the walk has moved past it, so callers can persist progress during a long backfill.

        When the walk ends inside the range (page cap hit, or no older reviews), the day it
        stopped in is yielded with `attrs["partial"] = True`; days it never reached are not
        yielded, so a rerun knows they are still missing.
        """
        rows: list[dict] = []
        current = last
        for r in self.iter_newest_first(app_id, max_pages):
            ts = r["timestamp_created"]
            if ts >= _day_start(last + timedelta(days=1)):
                continue
            while current >= first and ts < _day_start(current):
                yield current, pd.DataFrame(rows, columns=COLUMNS)
                rows, current = [], current - timedelta(days=1)
            if current < first:
                return
            rows.append(_to_row(app_id, r))
        if current >= first:
            partial = pd.DataFrame(rows, columns=COLUMNS)
            partial.attrs["partial"] = True
            yield current, partial

    def fetch_range(self, app_id: int, first: date, last: date, max_pages: int) -> pd.DataFrame:
        """All reviews for [first, last] that one walk reaches. `attrs["truncated"]` is True
        when some days in the range were not reached."""
        days = list(self.iter_days(app_id, first, last, max_pages))
        frames = [df for _, df in days if not df.empty]
        df = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=COLUMNS)
        df.attrs["truncated"] = (len(days) < (last - first).days + 1
                                 or any(d.attrs.get("partial") for _, d in days))
        return df

    def fetch_day(self, app_id: int, day: date, max_pages: int) -> pd.DataFrame:
        return self.fetch_range(app_id, day, day, max_pages)


def _day_start(day: date) -> int:
    return int(datetime(day.year, day.month, day.day, tzinfo=UTC).timestamp())


def _to_row(app_id: int, r: dict) -> dict:
    # Author ids are dropped on purpose (NFR-6).
    return {
        "review_id": str(r["recommendationid"]),
        "app_id": app_id,
        "language": r["language"],
        "review": r["review"],
        "voted_up": bool(r["voted_up"]),
        "timestamp_created": int(r["timestamp_created"]),
        "playtime_at_review": int(r.get("author", {}).get("playtime_at_review", 0)),
        "steam_purchase": bool(r.get("steam_purchase", False)),
        "received_for_free": bool(r.get("received_for_free", False)),
    }
