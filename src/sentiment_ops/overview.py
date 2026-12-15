"""Read-only summary of the data lake and monitoring history, for the web dashboard."""

import json
import re
from datetime import date

import fsspec
import pandas as pd

from sentiment_ops.config import Settings
from sentiment_ops.pipeline import PREPARED, report_path
from sentiment_ops.storage import read_partition

GAME_NAMES = {
    730: "Counter-Strike 2",
    553850: "Helldivers 2",
    252490: "Rust",
    2694490: "Path of Exile 2",
    1517290: "Battlefield 2042",
    1091500: "Cyberpunk 2077",
    1086940: "Baldur's Gate 3",
    892970: "Valheim",
}

_DAY = re.compile(r"date=(\d{4}-\d{2}-\d{2})")


def partition_days(s: Settings, layer: str) -> list[date]:
    fs, base = fsspec.core.url_to_fs(f"{s.data_root.rstrip('/')}/{layer}")
    if not fs.exists(base):
        return []
    days = {m.group(1) for p in fs.ls(base, detail=False) if (m := _DAY.search(p))}
    return sorted(date.fromisoformat(d) for d in days)


def _monitoring(s: Settings, day: date) -> dict | None:
    fs, path = fsspec.core.url_to_fs(report_path(s, day, "monitoring.json"))
    if not fs.exists(path):
        return None
    with fs.open(path) as f:
        return json.load(f)


def build_overview(s: Settings) -> dict:
    """Per-day review counts and monitoring decisions, plus totals per game."""
    # gcsfs caches directory listings per process; a rerun may have added files since.
    fsspec.core.url_to_fs(s.data_root)[0].invalidate_cache()
    days, frames = [], []
    for d in partition_days(s, PREPARED):
        df = read_partition(s.data_root, PREPARED, d)[["app_id", "label"]]
        frames.append(df.groupby("app_id")["label"].agg(["size", "sum"]))
        mon = _monitoring(s, d)
        days.append({
            "day": d.isoformat(),
            "reviews": len(df),
            "positive_rate": round(float(df["label"].mean()), 4) if len(df) else None,
            "monitoring": None if mon is None else {
                k: mon[k] for k in ("champion_version", "champion_macro_f1", "drift_share",
                                    "drifted_columns", "retrain", "reasons")
            },
        })
    games = (pd.concat(frames).groupby(level=0).sum() if frames
             else pd.DataFrame(columns=["size", "sum"]))
    return {
        "days": days,
        "games": [
            {"app_id": int(a), "name": GAME_NAMES.get(int(a), f"App {int(a)}"),
             "reviews": int(r["size"]), "positive_rate": round(r["sum"] / r["size"], 4)}
            for a, r in games.sort_values("size", ascending=False).iterrows()
        ],
        "thresholds": {"f1": s.f1_threshold, "drift": s.drift_threshold},
    }
