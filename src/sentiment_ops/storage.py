"""Date-partitioned parquet storage over fsspec: local paths in dev, gs:// in the cloud.

A partition is a directory `<root>/<layer>/date=YYYY-MM-DD/` holding one or more parquet
files (e.g. one per game in the raw layer). Reading a partition concatenates its files.
"""

from datetime import date

import fsspec
import pandas as pd

DEFAULT_FILE = "reviews.parquet"


def partition_dir(root: str, layer: str, day: date) -> str:
    return f"{root.rstrip('/')}/{layer}/date={day.isoformat()}"


def partition_path(root: str, layer: str, day: date, name: str = DEFAULT_FILE) -> str:
    return f"{partition_dir(root, layer, day)}/{name}"


def write_partition(df: pd.DataFrame, root: str, layer: str, day: date,
                    name: str = DEFAULT_FILE) -> str:
    """Overwrite one file of the day's partition, so reruns are idempotent."""
    path = partition_path(root, layer, day, name)
    fs, fs_path = fsspec.core.url_to_fs(path)
    fs.makedirs(fs_path.rsplit("/", 1)[0], exist_ok=True)
    with fs.open(fs_path, "wb") as f:
        df.to_parquet(f, index=False)
    return path


def _files(root: str, layer: str, day: date) -> tuple[fsspec.AbstractFileSystem, list[str]]:
    fs, d = fsspec.core.url_to_fs(partition_dir(root, layer, day))
    if not fs.exists(d):
        return fs, []
    return fs, sorted(p for p in fs.ls(d, detail=False) if p.endswith(".parquet"))


def read_partition(root: str, layer: str, day: date) -> pd.DataFrame:
    fs, files = _files(root, layer, day)
    if not files:
        raise FileNotFoundError(partition_dir(root, layer, day))
    frames = []
    for p in files:
        with fs.open(p, "rb") as f:
            frames.append(pd.read_parquet(f))
    return pd.concat(frames, ignore_index=True)


def partition_exists(root: str, layer: str, day: date, name: str | None = None) -> bool:
    """True if the partition has any file, or the named file when `name` is given."""
    fs, files = _files(root, layer, day)
    if name is None:
        return bool(files)
    return any(p.rsplit("/", 1)[-1] == name for p in files)
