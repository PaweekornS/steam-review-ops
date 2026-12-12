from datetime import date

import pandas as pd

from sentiment_ops.config import Settings
from sentiment_ops.pipeline import RAW, ingest, prepare_days, raw_file
from sentiment_ops.steam import COLUMNS
from sentiment_ops.storage import partition_exists, read_partition


class FakeClient:
    """Yields one review per day per game, newest day first, like SteamClient.iter_days."""

    def __init__(self):
        self.walks: list[int] = []

    def iter_days(self, app_id, first, last, max_pages):
        self.walks.append(app_id)
        d = last
        while d >= first:
            ts = int(pd.Timestamp(d, tz="UTC").timestamp()) + 3600
            yield d, pd.DataFrame([{
                "review_id": f"{app_id}-{d}", "app_id": app_id, "language": "english",
                "review": "fun game", "voted_up": True, "timestamp_created": ts,
                "playtime_at_review": 5, "steam_purchase": True, "received_for_free": False,
            }], columns=COLUMNS)
            d = d.fromordinal(d.toordinal() - 1)


def test_ingest_writes_per_game_files_and_skips_complete_games(tmp_path):
    s = Settings(data_root=str(tmp_path), steam_app_ids=[1, 2])
    first, last = date(2026, 12, 1), date(2026, 12, 3)
    client = FakeClient()

    counts = ingest(s, first, last, client=client)
    assert counts == {date(2026, 12, d): 2 for d in (1, 2, 3)}
    assert partition_exists(str(tmp_path), RAW, first, raw_file(2))
    assert len(read_partition(str(tmp_path), RAW, first)) == 2

    client.walks.clear()
    assert ingest(s, first, last, client=client, skip_existing=True) == {}
    assert client.walks == []

    prepare_days(s, [first, date(2026, 11, 30)])  # missing day is skipped, not an error
    assert len(read_partition(str(tmp_path), "prepared", first)) == 2
