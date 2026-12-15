from datetime import UTC, date, datetime

import responses

from sentiment_ops.schema import RawReviews
from sentiment_ops.steam import URL, SteamClient


def _ts(y, m, d, h=12):
    return int(datetime(y, m, d, h, tzinfo=UTC).timestamp())


def _review(rid, ts, up=True, lang="english"):
    return {
        "recommendationid": str(rid),
        "author": {"steamid": "secret", "playtime_at_review": 10},
        "language": lang,
        "review": f"text {rid}",
        "timestamp_created": ts,
        "voted_up": up,
        "steam_purchase": True,
        "received_for_free": False,
    }


@responses.activate
def test_fetch_day_keeps_only_target_day_and_stops_at_older():
    responses.get(URL, json={"response": {"cursor": "c1", "reviews": [
        _review(1, _ts(2026, 12, 11)),            # newer: skipped
        _review(2, _ts(2026, 12, 10, 20)),        # target day
    ]}})
    responses.get(URL, json={"response": {"cursor": "c2", "reviews": [
        _review(3, _ts(2026, 12, 10, 1), up=False, lang="thai"),
        _review(4, _ts(2026, 12, 9)),             # older: stop
    ]}})
    responses.get(URL, json={"response": {"cursor": "c3", "reviews": [_review(5, 1)]}})

    df = SteamClient(delay_s=0).fetch_day(730, date(2026, 12, 10), max_pages=10)

    assert df["review_id"].tolist() == ["2", "3"]
    assert df["voted_up"].tolist() == [True, False]
    assert len(responses.calls) == 2
    assert "steamid" not in df.columns
    RawReviews.validate(df)


@responses.activate
def test_fetch_day_respects_max_pages():
    for i in range(5):
        responses.get(URL, json={"response": {"cursor": f"c{i}", "reviews": [
            _review(i, _ts(2026, 12, 10)),
        ]}})
    df = SteamClient(delay_s=0).fetch_day(730, date(2026, 12, 10), max_pages=3)
    assert len(df) == 3 and df.attrs["truncated"]


@responses.activate
def test_iter_days_yields_each_day_once_walk_passes_it():
    responses.get(URL, json={"response": {"cursor": "c1", "reviews": [
        _review(1, _ts(2026, 12, 12)),
        _review(2, _ts(2026, 12, 11)),
        _review(3, _ts(2026, 12, 9)),  # 12-10 had no reviews
        _review(4, _ts(2026, 12, 8)),  # before range: stop
    ]}})
    days = list(SteamClient(delay_s=0).iter_days(730, date(2026, 12, 9), date(2026, 12, 11), 5))
    assert [(d.day, df["review_id"].tolist()) for d, df in days] == [
        (11, ["2"]), (10, []), (9, ["3"]),
    ]
    assert not any(df.attrs.get("partial") for _, df in days)
