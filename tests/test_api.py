from fastapi.testclient import TestClient
from mlflow.exceptions import MlflowException
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline

from sentiment_ops.api import LoadedModel, ModelHolder, create_app


def _model():
    texts = ["love it great", "amazing fun", "awful broken", "terrible refund"] * 5
    return make_pipeline(TfidfVectorizer(), LogisticRegression()).fit(texts, [1, 1, 0, 0] * 5)


def _missing(*_):
    raise MlflowException("not found")


def _client(loader, version_loader=_missing, **kw):
    holder = ModelHolder(loader, version_loader=version_loader, probe=lambda: None)
    return TestClient(create_app(holder, **kw))


def test_predict_and_model_info():
    with _client(lambda: LoadedModel(_model(), "3", {"holdout_day": "2026-12-12"})) as c:
        assert c.get("/health").status_code == 200

        r = c.post("/predict", json={"text": "[b]great[/b] fun, love it"})
        assert r.status_code == 200
        body = r.json()
        assert body["label"] == "positive" and body["model_version"] == "3"
        assert body["champion"] is True
        assert 0.5 <= body["confidence"] <= 1

        assert c.get("/model-info").json()["tags"]["holdout_day"] == "2026-12-12"
        metrics = c.get("/metrics").text
        assert 'predictions_total{label="positive",model_version="3"}' in metrics
        assert "champion_version 3.0" in metrics
        assert 'http_requests_total{method="POST",path="/predict",status="200"}' in metrics


def test_predict_with_a_chosen_version():
    loaded = []

    def by_version(v):
        loaded.append(v)
        return LoadedModel(_model(), v)

    with _client(lambda: LoadedModel(_model(), "3"), by_version) as c:
        for _ in range(2):
            body = c.post("/predict", json={"text": "awful", "model_version": "1"}).json()
            assert body["model_version"] == "1" and body["champion"] is False
        assert loaded == ["1"]  # cached after the first load

        assert c.post("/predict", json={"text": "x", "model_version": "3"}).json()["champion"]


def test_unknown_version_is_404():
    with _client(lambda: LoadedModel(_model(), "3")) as c:
        r = c.post("/predict", json={"text": "fun", "model_version": "99"})
        assert r.status_code == 404
        assert c.post("/predict", json={"text": "fun", "model_version": "v1"}).status_code == 422


def test_refresh_follows_the_champion_alias():
    versions = iter(["1", "2"])
    alias = {"v": "1"}
    holder = ModelHolder(lambda: LoadedModel(_model(), next(versions)), probe=lambda: alias["v"])
    assert holder.try_load() and holder.current.version == "1"
    holder.refresh()
    assert holder.current.version == "1"
    alias["v"] = "2"
    holder.refresh()
    assert holder.current.version == "2"


def test_models_and_overview_pass_through():
    with _client(lambda: LoadedModel(_model(), "1"),
                 versions=lambda: [{"version": "1", "champion": True}],
                 overview=lambda: {"days": []}) as c:
        assert c.get("/models").json()["versions"][0]["champion"] is True
        assert c.get("/overview").json() == {"days": []}


def test_without_champion_returns_503():
    with _client(_missing) as c:
        assert c.get("/health").status_code == 503
        assert c.post("/predict", json={"text": "hello"}).status_code == 503


def test_rejects_empty_text():
    with _client(lambda: LoadedModel(_model(), "1")) as c:
        assert c.post("/predict", json={"text": ""}).status_code == 422
