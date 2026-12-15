import json
from datetime import UTC, date, datetime, timedelta

import pandas as pd
import pytest
import responses

from sentiment_ops.completeness import IncompleteDataError, check_days, verify_days
from sentiment_ops.config import Settings
from sentiment_ops.pipeline import RAW, days_between, ingest, raw_file, report_path
from sentiment_ops.steam import COLUMNS, HISTOGRAM_URL, URL, Histogram, SteamClient
from sentiment_ops.storage import partition_exists, write_partition

YESTERDAY = datetime.now(UTC).date() - timedelta(days=1)


def _store(s, app_id, day, n):
    df = pd.DataFrame({"review_id": [str(i) for i in range(n)]})
    write_partition(df, s.data_root, RAW, day, raw_file(app_id))


def test_short_or_missing_game_days_fail_and_are_reported(tmp_path):
    s = Settings(data_root=str(tmp_path), steam_app_ids=[1, 2, 3])
    _store(s, 1, YESTERDAY, 98)  # 2% short is normal
    _store(s, 2, YESTERDAY, 31)  # what the Steam-only default did to Path of Exile 2
    # game 3 was never fetched

    with pytest.raises(IncompleteDataError, match="2 game-periods"):
        verify_days(s, [YESTERDAY], lambda app_id: Histogram({YESTERDAY: 100}, {}))

    with open(report_path(s, YESTERDAY, "completeness.json")) as f:
        rows = json.load(f)
    assert [(r["app_id"], r["reviews"], r["status"]) for r in rows] == [
        (1, 98, "ok"), (2, 31, "low"), (3, None, "missing"),
    ]


def test_small_games_may_miss_a_few_reviews(tmp_path):
    s = Settings(data_root=str(tmp_path), steam_app_ids=[1])
    _store(s, 1, YESTERDAY, 7)
    assert verify_days(s, [YESTERDAY], lambda _: Histogram({YESTERDAY: 8}, {}))


def test_old_days_are_checked_through_their_full_month(tmp_path):
    s = Settings(data_root=str(tmp_path), steam_app_ids=[1])
    days = days_between(date(2026, 1, 31), date(2026, 2, 28))
    for d in days:
        _store(s, 1, d, 10)
    steam = Histogram({}, {date(2026, 1, 1): 9999, date(2026, 2, 1): 500})

    by_period = {c.period: c.status for c in check_days(s, days, lambda _: steam)}

    assert by_period["2026-02"] == "low"  # 280 of 500
    assert by_period["2026-02-10"] == "unverified"
    assert "2026-01" not in by_period  # only one day of January is in the range


def test_ingest_refuses_a_day_that_is_not_over(tmp_path):
    s = Settings(data_root=str(tmp_path), steam_app_ids=[1])
    with pytest.raises(ValueError, match="not over yet"):
        ingest(s, YESTERDAY, YESTERDAY + timedelta(days=1))


def test_ingest_does_not_store_a_day_the_walk_stopped_inside(tmp_path):
    class Truncated:
        def iter_days(self, app_id, first, last, max_pages):
            df = pd.DataFrame(columns=COLUMNS)
            df.attrs["partial"] = True
            yield last, df

    s = Settings(data_root=str(tmp_path), steam_app_ids=[1])
    assert ingest(s, YESTERDAY, YESTERDAY, client=Truncated()) == {}
    assert not partition_exists(s.data_root, RAW, YESTERDAY, raw_file(1))


@responses.activate
def test_client_asks_for_all_purchase_types_and_reads_the_histogram():
    responses.get(URL, json={"response": {"cursor": "*", "reviews": []}})
    list(SteamClient(delay_s=0).iter_newest_first(730, 1))
    assert responses.calls[0].request.params["purchase_type"] == "1"

    def row(y, m, d):
        return {"date": int(datetime(y, m, d, tzinfo=UTC).timestamp()),
                "recommendations_up": 7, "recommendations_down": 3}

    results = {"rollup_type": "month", "rollups": [row(2026, 11, 1)], "recent": [row(2026, 12, 14)]}
    responses.get(HISTOGRAM_URL.format(app_id=730), json={"success": 1, "results": results})
    h = SteamClient(delay_s=0).histogram(730)
    assert h == Histogram({date(2026, 12, 14): 10}, {date(2026, 11, 1): 10})
