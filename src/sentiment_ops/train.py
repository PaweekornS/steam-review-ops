"""Build, fit and evaluate candidate pipelines; log every run to MLflow (ADR 0003)."""

from dataclasses import dataclass

import mlflow
import numpy as np
import pandas as pd
from mlflow.models import infer_signature
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, classification_report, f1_score
from sklearn.pipeline import Pipeline
from xgboost import XGBClassifier

LABELS = ["negative", "positive"]
XGB_TYPES = ["xgboost.core.Booster", "xgboost.sklearn.XGBClassifier"]


def _tfidf(max_features: int) -> TfidfVectorizer:
    # char_wb n-grams work for languages without spaces (Thai, Chinese, Japanese).
    return TfidfVectorizer(
        analyzer="char_wb", ngram_range=(2, 5), max_features=max_features,
        min_df=2, sublinear_tf=True, lowercase=True,
    )


def candidates(y_train: np.ndarray, max_features: int = 50_000) -> dict[str, Pipeline]:
    neg, pos = np.bincount(y_train, minlength=2)
    return {
        "logreg": Pipeline([
            ("tfidf", _tfidf(max_features)),
            ("clf", LogisticRegression(C=2.0, max_iter=1000, class_weight="balanced")),
        ]),
        "xgboost": Pipeline([
            ("tfidf", _tfidf(max_features)),
            ("clf", XGBClassifier(
                n_estimators=300, max_depth=6, learning_rate=0.1, subsample=0.8,
                tree_method="hist", scale_pos_weight=neg / max(pos, 1), n_jobs=-1,
            )),
        ]),
    }


def evaluate(model, texts: pd.Series, y: np.ndarray) -> dict[str, float]:
    pred = model.predict(texts.tolist())
    return {
        "macro_f1": float(f1_score(y, pred, average="macro", zero_division=0)),
        "accuracy": float(accuracy_score(y, pred)),
        "f1_negative": float(f1_score(y, pred, pos_label=0, zero_division=0)),
    }


@dataclass
class TrainResult:
    name: str
    run_id: str
    model_uri: str
    metrics: dict[str, float]


def train_and_log(train: pd.DataFrame, holdout: pd.DataFrame, tags: dict[str, str]) -> TrainResult:
    """Fit every candidate, log each as an MLflow run, return the best by holdout macro F1."""
    y_train = train["label"].to_numpy()
    y_hold = holdout["label"].to_numpy()
    results: list[TrainResult] = []
    for name, pipe in candidates(y_train).items():
        with mlflow.start_run(run_name=name, tags=tags) as run:
            mlflow.log_params({
                "model": name,
                "n_train": len(train),
                "n_holdout": len(holdout),
                "positive_rate_train": round(float(y_train.mean()), 4),
                **{k: v for k, v in pipe.get_params().items()
                   if k.startswith(("tfidf__ngram", "tfidf__max_features", "clf__C",
                                    "clf__n_estimators", "clf__max_depth"))},
            })
            pipe.fit(train["text"].tolist(), y_train)
            metrics = evaluate(pipe, holdout["text"], y_hold)
            mlflow.log_metrics(metrics)
            report = classification_report(
                y_hold, pipe.predict(holdout["text"].tolist()),
                labels=[0, 1], target_names=LABELS, output_dict=True, zero_division=0,
            )
            mlflow.log_dict(report, "classification_report.json")
            mlflow.log_dict(
                holdout["language"].value_counts().head(20).to_dict(), "holdout_languages.json"
            )
            # Served with the sklearn flavor on a list of strings; no input_example, because
            # MLflow would validate it through pyfunc, which passes a DataFrame to TF-IDF.
            example = ["Great game, totally worth it", "เกมนี้แย่มาก ไม่คุ้มเลย"]
            info = mlflow.sklearn.log_model(
                pipe, name="model", skops_trusted_types=XGB_TYPES,
                signature=infer_signature(example, pipe.predict_proba(example)),
            )
            results.append(TrainResult(name, run.info.run_id, info.model_uri, metrics))
    return max(results, key=lambda r: r.metrics["macro_f1"])
