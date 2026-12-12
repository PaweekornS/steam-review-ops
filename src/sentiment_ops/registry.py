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
