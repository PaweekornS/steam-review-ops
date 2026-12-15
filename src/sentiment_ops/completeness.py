"""Did we really get every review? Checks stored raw files per game and day.

Our counts are compared with the histogram behind the review graph on Steam's store pages,
which is independent of the API we page through (ADR 0010). Steam gives daily totals for
about the last 30 days and monthly totals before that, so an older day can only be checked
for presence, and through its month when the whole month is in the range. For some games the
histogram counts Steam purchases only, so there it is a lower bound (ADR 0010).
"""

import calendar
import json
import logging
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime, timedelta

import fsspec
import pandas as pd

from sentiment_ops.config import Settings
from sentiment_ops.pipeline import RAW, raw_file, report_path
from sentiment_ops.steam import Histogram, SteamClient
from sentiment_ops.storage import partition_path

log = logging.getLogger(__name__)

# Days back for which Steam still publishes daily totals.
DAILY_HISTORY_DAYS = 30

OK, MISSING, LOW, UNVERIFIED = "ok", "missing", "low", "unverified"


class IncompleteDataError(RuntimeError):
    """Raw data is missing or short of Steam's own totals."""


@dataclass(frozen=True)
class Check:
    app_id: int
    period: str  # "2026-12-14", or "2026-11" for a whole month
    reviews: int | None  # None when the file does not exist
    steam: int | None  # None when Steam has no total for the period
    status: str

    @property
    def failed(self) -> bool:
        return self.status in (MISSING, LOW)


def _status(s: Settings, reviews: int | None, steam: int | None) -> str:
    if reviews is None:
        return MISSING
    if steam is None:
        return UNVERIFIED
    short = steam - reviews
    if short > s.completeness_slack and reviews < s.completeness_min_ratio * steam:
        return LOW
    return OK


def _stored_count(s: Settings, day: date, app_id: int) -> int | None:
    path = partition_path(s.data_root, RAW, day, raw_file(app_id))
    fs, fs_path = fsspec.core.url_to_fs(path)
    if not fs.exists(fs_path):
        return None
    with fs.open(fs_path, "rb") as f:
        return len(pd.read_parquet(f, columns=["review_id"]))


def _full_months(days: list[date]) -> list[date]:
    present = set(days)
    return [
        first for first in sorted({d.replace(day=1) for d in days})
        if all(first + timedelta(days=i) in present
               for i in range(calendar.monthrange(first.year, first.month)[1]))
    ]


def check_days(s: Settings, days: list[date],
               histogram: Callable[[int], Histogram] | None = None) -> list[Check]:
    """One check per game and day, plus one per game and full calendar month in `days`."""
    histogram = histogram or SteamClient(delay_s=s.steam_request_delay_s).histogram
    months = _full_months(days)
    oldest_daily = datetime.now(UTC).date() - timedelta(days=DAILY_HISTORY_DAYS)
    need_steam = bool(months) or max(days) >= oldest_daily
    checks: list[Check] = []
    for app_id in s.steam_app_ids:
        steam = histogram(app_id) if need_steam else Histogram({}, {})
        counts = {d: _stored_count(s, d, app_id) for d in days}
        for d, n in counts.items():
            total = steam.daily.get(d)
            checks.append(Check(app_id, d.isoformat(), n, total, _status(s, n, total)))
        for m in months:
            n = sum(c or 0 for d, c in counts.items() if d.replace(day=1) == m)
            total = steam.monthly.get(m)
            checks.append(Check(app_id, m.strftime("%Y-%m"), n, total, _status(s, n, total)))
    return checks


def verify_days(s: Settings, days: list[date],
                histogram: Callable[[int], Histogram] | None = None) -> list[Check]:
    """Write reports/date=D/completeness.json for each day, then raise if anything is short."""
    checks = check_days(s, days, histogram)
    for d in days:
        rows = [asdict(c) for c in checks if c.period == d.isoformat()]
        path = report_path(s, d, "completeness.json")
        fs, fs_path = fsspec.core.url_to_fs(path)
        fs.makedirs(fs_path.rsplit("/", 1)[0], exist_ok=True)
        with fs.open(fs_path, "w") as f:
            json.dump(rows, f, indent=2)

    for app_id in s.steam_app_ids:
        mine = [c for c in checks if c.app_id == app_id]
        log.info("app %s: %s", app_id,
                 {st: sum(c.status == st for c in mine) for st in (OK, UNVERIFIED, LOW, MISSING)})
    failed = [c for c in checks if c.failed]
    for c in failed:
        log.error("app %s %s: %s (have %s, Steam counts %s)",
                  c.app_id, c.period, c.status, c.reviews, c.steam)
    if failed:
        raise IncompleteDataError(
            f"{len(failed)} game-periods are incomplete, e.g. "
            + "; ".join(f"app {c.app_id} {c.period} {c.status} {c.reviews}/{c.steam}"
                        for c in failed[:5])
            + ". Refetch the range with steam_backfill and overwrite=true.")
    return checks
