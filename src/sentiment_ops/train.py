"""Build, fit and evaluate candidate pipelines; log every run to MLflow (ADR 0003)."""

from dataclasses import dataclass

import mlflow
import numpy as np
import pandas as pd
from mlflow.models import infer_signature
from scipy.sparse import csr_matrix
from sklearn.base import ClassifierMixin
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression, SGDClassifier
from sklearn.metrics import accuracy_score, classification_report, f1_score
from sklearn.naive_bayes import ComplementNB
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.svm import LinearSVC
from sklearn.utils.class_weight import compute_sample_weight

LABELS = ["negative", "positive"]
# scikit-learn internals that skops does not trust by default: the SVM's calibration, the
# forest's trees.
TRUSTED_TYPES = [
    "sklearn.calibration._CalibratedClassifier",
    "sklearn.calibration._SigmoidCalibration",
    "sklearn.tree._tree.Tree",
]


def build_features(max_features: int = 50_000) -> FeatureUnion:
    """Character and word n-grams; `max_features` applies to each."""
    shared = {"max_features": max_features, "min_df": 2, "sublinear_tf": True}
    return FeatureUnion([
        # char_wb n-grams work for languages without spaces (Thai, Chinese, Japanese).
        ("char", TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), **shared)),
        ("word", TfidfVectorizer(ngram_range=(1, 2), **shared)),
    ])


def fit_features(texts: list[str]) -> tuple[FeatureUnion, csr_matrix]:
    features = build_features()
    x = features.fit_transform(texts)
    for _, tfidf in features.transformer_list:
        # scikit-learn leaves numpy ints here and skops writes each one to its own file:
        # 50k files per vectorizer, minutes to save and load.
        tfidf.vocabulary_ = {term: int(i) for term, i in tfidf.vocabulary_.items()}
    return features, x


def candidates() -> dict[str, ClassifierMixin]:
    """Every candidate must support `sample_weight` (class balancing) and `predict_proba`
    (confidence in the API, score drift in monitoring)."""
    return {
        "logreg": LogisticRegression(C=2.0, max_iter=1000),
        "complement_nb": ComplementNB(alpha=0.3),
        # LinearSVC has no probabilities of its own.
        "linear_svm": CalibratedClassifierCV(LinearSVC(C=0.2), cv=3, ensemble=False),
        "sgd": SGDClassifier(loss="modified_huber", alpha=1e-4, random_state=0),
        "random_forest": RandomForestClassifier(
            n_estimators=200, min_samples_leaf=3, n_jobs=-1, random_state=0,
        ),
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


def log_pipeline(pipe: Pipeline) -> str:
    """Save a fitted pipeline to the active run and return its model URI."""
    # Served with the sklearn flavor on a list of strings; no input_example, because
    # MLflow would validate it through pyfunc, which passes a DataFrame to TF-IDF.
    example = ["Great game, totally worth it", "เกมนี้แย่มาก ไม่คุ้มเลย"]
    return mlflow.sklearn.log_model(
        pipe, name="model", skops_trusted_types=TRUSTED_TYPES,
        signature=infer_signature(example, pipe.predict_proba(example)),
    ).model_uri


def train_and_log(train: pd.DataFrame, holdout: pd.DataFrame, tags: dict[str, str]) -> TrainResult:
    """Fit every candidate and log each as an MLflow run; return the best by holdout macro F1.

    Only the winner's model is saved: at 76-270 MB each, keeping all five would cost about
    600 MB per retrain.
    """
    y_train = train["label"].to_numpy()
    y_hold = holdout["label"].to_numpy()
    features, x_train = fit_features(train["text"].tolist())
    weights = compute_sample_weight("balanced", y_train)
    fitted: list[tuple[str, str, Pipeline, dict[str, float]]] = []
    for name, clf in candidates().items():
        with mlflow.start_run(run_name=name, tags=tags) as run:
            mlflow.log_params({
                "model": name,
                "n_train": len(train),
                "n_holdout": len(holdout),
                "positive_rate_train": round(float(y_train.mean()), 4),
                "features": "tfidf char_wb(2,5) + word(1,2)",
                **{f"clf__{k}": v for k, v in clf.get_params().items()
                   if k in ("C", "alpha", "estimator__C", "loss", "n_estimators",
                            "min_samples_leaf")},
            })
            clf.fit(x_train, y_train, sample_weight=weights)
            pipe = Pipeline([("features", features), ("clf", clf)])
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
            fitted.append((name, run.info.run_id, pipe, metrics))

    name, run_id, pipe, metrics = max(fitted, key=lambda f: f[3]["macro_f1"])
    with mlflow.start_run(run_id=run_id):
        model_uri = log_pipeline(pipe)
    return TrainResult(name, run_id, model_uri, metrics)
