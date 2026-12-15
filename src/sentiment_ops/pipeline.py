"""Pipeline steps shared by the Airflow DAG and the bootstrap command.

Every step takes explicit days and overwrites its own partitions, so reruns are idempotent.
"""

import json
import logging
import tempfile
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import fsspec
import mlflow
import pandas as pd

from sentiment_ops.config import Settings
from sentiment_ops.features import prepare
from sentiment_ops.monitor import MonitorResult, run_monitoring
from sentiment_ops.registry import (
    CHAMPION,
    MODEL_NAME,
    PromotionDecision,
    register_and_maybe_promote,
)
from sentiment_ops.schema import RawReviews
from sentiment_ops.steam import SteamClient
from sentiment_ops.storage import partition_exists, read_partition, write_partition
from sentiment_ops.train import train_and_log

log = logging.getLogger(__name__)

RAW, PREPARED, REPORTS = "raw", "prepared", "reports"


def days_between(first: date, last: date) -> list[date]:
    return [first + timedelta(days=i) for i in range((last - first).days + 1)]


def raw_file(app_id: int) -> str:
    return f"app={app_id}.parquet"


def ingest(s: Settings, first: date, last: date, client: SteamClient | None = None,
           max_pages: int | None = None, skip_existing: bool = False,
           app_ids: list[int] | None = None) -> dict[date, int]:
    """Fetch [first, last] and write raw/date=D/app=<id>.parquet per game and day.

    Each day is written as soon as the walk passes it, so an interrupted backfill keeps
    its progress; with `skip_existing`, a game whose days are all present is not fetched.
    Incomplete days are never written: a stored file would be skipped forever after. So a day
    that is not over yet (UTC) is refused, and a day the walk stopped inside is dropped.
    Returns review counts per day for what was written in this call.
    """
    if last >= datetime.now(UTC).date():
        raise ValueError(f"{last} is not over yet (UTC); the last day to fetch is yesterday")
    days = days_between(first, last)
    client = client or SteamClient(delay_s=s.steam_request_delay_s)
    pages = max_pages or s.steam_max_pages_per_day * len(days)
    counts: dict[date, int] = {}
    for app_id in app_ids or s.steam_app_ids:
        name = raw_file(app_id)
        if skip_existing and all(partition_exists(s.data_root, RAW, d, name) for d in days):
            log.info("app %s: all days present, skipping", app_id)
            continue
        written = 0
        for d, df in client.iter_days(app_id, first, last, pages):
            if df.attrs.get("partial"):
                log.warning("app %s: walk stopped inside %s (page cap reached or no older "
                            "reviews); day not stored", app_id, d)
                continue
            df = RawReviews.validate(df.drop_duplicates("review_id"))
            write_partition(df, s.data_root, RAW, d, name)
            counts[d] = counts.get(d, 0) + len(df)
            written += 1
        log.info("app %s: wrote %d of %d days", app_id, written, len(days))
        if written == 0:
            log.warning("app %s: no reviews for %s..%s; check the API still returns fresh "
                        "reviews for this game", app_id, first, last)
    return counts


def prepare_days(s: Settings, days: list[date]) -> None:
    for d in days:
        if not partition_exists(s.data_root, RAW, d):
            log.warning("no raw data for %s; skipping prepare", d)
            continue
        write_partition(prepare(read_partition(s.data_root, RAW, d)), s.data_root, PREPARED, d)


def load_prepared(s: Settings, days: list[date]) -> pd.DataFrame:
    frames = [read_partition(s.data_root, PREPARED, d) for d in days
              if partition_exists(s.data_root, PREPARED, d)]
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def train_on_window(s: Settings, end: date) -> PromotionDecision:
    """Train on the window ending the day before `end`, hold out `end`, maybe promote."""
    train_days = days_between(end - timedelta(days=s.train_window_days), end - timedelta(days=1))
    train = load_prepared(s, train_days)
    holdout = load_prepared(s, [end])
    if train.empty or holdout.empty:
        raise ValueError(f"not enough data to train for {end}: "
                         f"train={len(train)} holdout={len(holdout)}")
    tags = {
        "train_start": train_days[0].isoformat(),
        "train_end": train_days[-1].isoformat(),
        "holdout_day": end.isoformat(),
    }
    mlflow.set_experiment(s.mlflow_experiment)
    best = train_and_log(train, holdout, tags)
    decision = register_and_maybe_promote(best, holdout, tags)
    log.info("best=%s decision=%s", best.name, decision)
    return decision


def monitor_day(s: Settings, day: date) -> MonitorResult | None:
    """Evaluate the champion on `day` and check drift against its training window.

    Returns None when there is no champion yet (the caller should train).
    Writes reports/date=D/drift.html and monitoring.json.
    """
    from mlflow import MlflowClient
    from mlflow.exceptions import MlflowException

    try:
        mv = MlflowClient().get_model_version_by_alias(MODEL_NAME, CHAMPION)
    except MlflowException:
        return None
    model = mlflow.sklearn.load_model(f"models:/{MODEL_NAME}/{mv.version}")
    ref_days = days_between(date.fromisoformat(mv.tags["train_start"]),
                            date.fromisoformat(mv.tags["train_end"]))
    reference = load_prepared(s, ref_days)
    current = load_prepared(s, [day])
    if current.empty:
        raise ValueError(f"no prepared data for {day}")
    if reference.empty:
        # The champion's training window may be gone (e.g. a fresh data root): use the window
        # before `day` instead so drift is still measured against recent history.
        reference = load_prepared(
            s, days_between(day - timedelta(days=s.train_window_days), day - timedelta(days=1))
        )

    with tempfile.TemporaryDirectory() as tmp:
        html = Path(tmp) / "drift.html"
        result = run_monitoring(day.isoformat(), current, reference, model, str(mv.version),
                                s.f1_threshold, s.drift_threshold, str(html))
        _upload(html, report_path(s, day, "drift.html"))
    with fsspec.open(report_path(s, day, "monitoring.json"), "w") as f:
        json.dump(result.to_dict(), f, indent=2)
    log.info("monitoring %s: %s", day, result)
    return result


def report_path(s: Settings, day: date, name: str) -> str:
    return f"{s.data_root.rstrip('/')}/{REPORTS}/date={day.isoformat()}/{name}"


def _upload(local: Path, dest: str) -> None:
    fs, path = fsspec.core.url_to_fs(dest)
    fs.makedirs(path.rsplit("/", 1)[0], exist_ok=True)
    fs.put_file(str(local), path)
