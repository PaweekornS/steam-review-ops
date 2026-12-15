"""Champion/challenger promotion in the MLflow model registry (ADR 0004)."""

from dataclasses import dataclass

import mlflow
import pandas as pd
from mlflow import MlflowClient
from mlflow.exceptions import MlflowException

from sentiment_ops.train import TrainResult, evaluate

MODEL_NAME = "sentiment"
CHAMPION = "champion"


def champion_uri(name: str = MODEL_NAME) -> str:
    return f"models:/{name}@{CHAMPION}"


def load_champion(name: str = MODEL_NAME):
    """The champion sklearn pipeline, or None if no champion exists yet."""
    try:
        return mlflow.sklearn.load_model(champion_uri(name))
    except MlflowException:
        return None


def champion_version(name: str = MODEL_NAME) -> str | None:
    try:
        return str(MlflowClient().get_model_version_by_alias(name, CHAMPION).version)
    except MlflowException:
        return None


def list_versions(name: str = MODEL_NAME) -> list[dict]:
    """Every registered version, newest first, with its training data and holdout metrics."""
    client = MlflowClient()
    try:
        champ = str(client.get_registered_model(name).aliases.get(CHAMPION, ""))
    except MlflowException:
        return []
    out = []
    for mv in client.search_model_versions(f"name='{name}'"):
        run = client.get_run(mv.run_id).data
        params = run.params
        out.append({
            "version": str(mv.version),
            "champion": str(mv.version) == champ,
            "created_at": mv.creation_timestamp,
            "model_type": mv.tags.get("model_type", params.get("model")),
            "train_start": mv.tags.get("train_start"),
            "train_end": mv.tags.get("train_end"),
            "holdout_day": mv.tags.get("holdout_day"),
            "n_train": _int(params.get("n_train")),
            "n_holdout": _int(params.get("n_holdout")),
            "positive_rate_train": _float(params.get("positive_rate_train")),
            "metrics": {k: round(v, 4) for k, v in run.metrics.items()},
        })
    return sorted(out, key=lambda v: int(v["version"]), reverse=True)


def _int(v: str | None) -> int | None:
    return int(v) if v is not None else None


def _float(v: str | None) -> float | None:
    return float(v) if v is not None else None


@dataclass
class PromotionDecision:
    promoted: bool
    version: str
    challenger_f1: float
    champion_f1: float | None


def register_and_maybe_promote(
    result: TrainResult, holdout: pd.DataFrame, tags: dict[str, str], name: str = MODEL_NAME,
) -> PromotionDecision:
    """Register the challenger; move the champion alias only if it wins on the same holdout."""
    client = MlflowClient()
    champion = load_champion(name)
    champion_f1 = (
        evaluate(champion, holdout["text"], holdout["label"].to_numpy())["macro_f1"]
        if champion is not None else None
    )
    challenger_f1 = result.metrics["macro_f1"]

    mv = mlflow.register_model(result.model_uri, name)
    client.set_model_version_tag(name, mv.version, "model_type", result.name)
    client.set_model_version_tag(name, mv.version, "holdout_macro_f1", f"{challenger_f1:.4f}")
    for k, v in tags.items():
        client.set_model_version_tag(name, mv.version, k, v)

    promoted = champion_f1 is None or challenger_f1 > champion_f1
    if promoted:
        client.set_registered_model_alias(name, CHAMPION, mv.version)
    return PromotionDecision(promoted, str(mv.version), challenger_f1, champion_f1)
