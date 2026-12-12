from fastapi.testclient import TestClient
from mlflow.exceptions import MlflowException
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline

from sentiment_ops.api import LoadedModel, ModelHolder, create_app


def _model():
    texts = ["love it great", "amazing fun", "awful broken", "terrible refund"] * 5
    return make_pipeline(TfidfVectorizer(), LogisticRegression()).fit(texts, [1, 1, 0, 0] * 5)


def _client(loader):
    return TestClient(create_app(ModelHolder(loader)))


def test_predict_and_model_info():
    with _client(lambda: LoadedModel(_model(), "3", {"holdout_day": "2026-12-12"})) as c:
        assert c.get("/health").status_code == 200

        r = c.post("/predict", json={"text": "[b]great[/b] fun, love it"})
        assert r.status_code == 200
        body = r.json()
        assert body["label"] == "positive" and body["model_version"] == "3"
        assert 0.5 <= body["confidence"] <= 1

        assert c.get("/model-info").json()["tags"]["holdout_day"] == "2026-12-12"
        metrics = c.get("/metrics").text
        assert 'predictions_total{label="positive",model_version="3"}' in metrics
        assert 'http_requests_total{method="POST",path="/predict",status="200"}' in metrics


def test_without_champion_returns_503():
    def missing():
        raise MlflowException("no alias")

    with _client(missing) as c:
        assert c.get("/health").status_code == 503
        assert c.post("/predict", json={"text": "hello"}).status_code == 503


def test_rejects_empty_text():
    with _client(lambda: LoadedModel(_model(), "1")) as c:
        assert c.post("/predict", json={"text": ""}).status_code == 422
