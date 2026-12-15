"""Daily monitoring: champion F1 on the new labelled day + Evidently drift (ADR 0004)."""

from dataclasses import asdict, dataclass

import pandas as pd
from evidently import Report
from evidently.presets import DataDriftPreset

from sentiment_ops.train import evaluate

# Compared between reference (champion's training data) and the new day. app_id is left out:
# per-game page caps make the game mix an artifact of fetching, not of the data.
#
# Distance metrics instead of p-value tests: with thousands of rows a day, KS / chi-square
# flag trivial differences and every day would "drift".
DRIFT_PRESET = dict(num_method="wasserstein", cat_method="jensenshannon",
                    num_threshold=0.1, cat_threshold=0.1)


def drift_frame(df: pd.DataFrame, model) -> pd.DataFrame:
    return pd.DataFrame({
        "text_length": df["text"].str.len().clip(upper=2000),
        "language": df["language"].astype(str),
        "label": df["label"].astype(str),
        "champion_score": model.predict_proba(df["text"].tolist())[:, 1],
    })


@dataclass
class MonitorResult:
    day: str
    n_current: int
    n_reference: int
    champion_version: str
    champion_macro_f1: float
    drift_share: float
    drifted_columns: list[str]
    retrain: bool
    reasons: list[str]

    def to_dict(self) -> dict:
        return asdict(self)


def decide(f1: float, drift_share: float, f1_threshold: float,
           drift_threshold: float) -> tuple[bool, list[str]]:
    reasons = []
    if f1 < f1_threshold:
        reasons.append(f"macro F1 {f1:.3f} < {f1_threshold}")
    if drift_share > drift_threshold:
        reasons.append(f"drift share {drift_share:.2f} > {drift_threshold}")
    return bool(reasons), reasons


def run_monitoring(day: str, current: pd.DataFrame, reference: pd.DataFrame, model,
                   champion_version: str, f1_threshold: float, drift_threshold: float,
                   html_path: str | None = None) -> MonitorResult:
    f1 = evaluate(model, current["text"], current["label"].to_numpy())["macro_f1"]
    snapshot = Report([DataDriftPreset(**DRIFT_PRESET)]).run(
        drift_frame(current, model), drift_frame(reference, model)
    )
    if html_path:
        snapshot.save_html(html_path)
    share, drifted = _drift_summary(snapshot.dict())
    retrain, reasons = decide(f1, share, f1_threshold, drift_threshold)
    return MonitorResult(day, len(current), len(reference), champion_version, round(f1, 4),
                         round(share, 4), drifted, retrain, reasons)


def _drift_summary(report: dict) -> tuple[float, list[str]]:
    share, drifted = 0.0, []
    for m in report["metrics"]:
        cfg, value = m["config"], m["value"]
        if cfg["type"].endswith("DriftedColumnsCount"):
            share = float(value["share"])
        elif cfg["type"].endswith("ValueDrift"):
            # p-value methods drift when value < threshold; distance methods when value >= it.
            p_value = "p_value" in m["metric_name"]
            if (value < cfg["threshold"]) if p_value else (value >= cfg["threshold"]):
                drifted.append(cfg["column"])
    return share, drifted
