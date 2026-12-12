from datetime import date

import pandas as pd

from sentiment_ops.storage import partition_exists, read_partition, write_partition


def test_write_is_idempotent_overwrite(tmp_path):
    root = str(tmp_path)
    day = date(2026, 12, 10)
    assert not partition_exists(root, "raw", day)
    write_partition(pd.DataFrame({"a": [1, 2]}), root, "raw", day)
    write_partition(pd.DataFrame({"a": [3]}), root, "raw", day)
    assert partition_exists(root, "raw", day)
    assert read_partition(root, "raw", day)["a"].tolist() == [3]
