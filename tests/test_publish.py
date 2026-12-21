"""The path a trained model takes to a visitor: MLflow registry -> release -> API."""

import mlflow
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from sentiment_ops.api import ModelStore, create_app
from sentiment_ops.config import Settings
from sentiment_ops.publish import publish
from sentiment_ops.registry import register_and_maybe_promote
from sentiment_ops.serving import load_model, read_release
from sentiment_ops.train import train_and_log


def _frame(n: int) -> pd.DataFrame:
    texts = ["great game love it", "best game ever", "boring and broken", "worst game refund"]
    return pd.DataFrame({"text": texts * n, "label": [1, 1, 0, 0] * n, "language": "english"})


@pytest.fixture
def registry(tmp_path):
    mlflow.set_tracking_uri(f"sqlite:///{tmp_path.as_posix()}/mlflow.db")
    # Artifacts under tmp_path too, so nothing is written to the working directory.
    mlflow.create_experiment("test", artifact_location=(tmp_path / "artifacts").as_uri())
    mlflow.set_experiment("test")
    yield
    mlflow.set_tracking_uri(None)


def _train_one():
    register_and_maybe_promote(train_and_log(_frame(20), _frame(3), tags={}), _frame(3), tags={})


def test_published_versions_are_served_without_mlflow(registry, tmp_path):
    s = Settings(data_root=str(tmp_path / "lake"))
    assert publish(s) is None and read_release(s.data_root) is None

    _train_one()
    publish(s)
    _train_one()  # v2 ties, so v1 stays champion
    publish(s)

    mlflow.set_tracking_uri("http://127.0.0.1:9")  # nothing listens here: the VM is off
    store = ModelStore(lambda: read_release(s.data_root), lambda r: load_model(s.data_root, r))
    with TestClient(create_app(store)) as c:
        assert [v["version"] for v in c.get("/models").json()["versions"]] == ["2", "1"]
        champion = c.post("/predict", json={"text": "love it, best game"}).json()
        assert champion["model_version"] == "1" and champion["label"] == "positive"
        other = c.post("/predict", json={"text": "boring refund", "model_version": "2"}).json()
        assert other["champion"] is False and other["label"] == "negative"
