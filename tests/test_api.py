from fastapi.testclient import TestClient
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline

from sentiment_ops.api import ModelStore, create_app


def _model():
    texts = ["love it great", "amazing fun", "awful broken", "terrible refund"] * 5
    return make_pipeline(TfidfVectorizer(), LogisticRegression()).fit(texts, [1, 1, 0, 0] * 5)


def _release(champion: str, versions: tuple[str, ...] = ("1", "2", "3")) -> dict:
    return {
        "versions": [{"version": v, "run_id": f"run{v}", "champion": v == champion,
                      "holdout_day": "2026-12-12"} for v in versions],
        "overview": {"days": []},
    }


def _client(release, load=lambda run_id: _model(), **kw):
    return TestClient(create_app(ModelStore(lambda: release, load, **kw)))


def test_predict_and_model_info():
    with _client(_release("3")) as c:
        assert c.get("/health").json() == {"status": "ok", "model_version": "3"}

        r = c.post("/predict", json={"text": "[b]great[/b] fun, love it"})
        assert r.status_code == 200
        body = r.json()
        assert body["label"] == "positive" and body["model_version"] == "3"
        assert body["champion"] is True
        assert 0.5 <= body["confidence"] <= 1

        assert c.get("/model-info").json()["holdout_day"] == "2026-12-12"
        metrics = c.get("/metrics").text
        assert 'predictions_total{label="positive",model_version="3"}' in metrics
        assert "champion_version 3.0" in metrics
        assert 'http_requests_total{method="POST",path="/predict",status="200"}' in metrics


def test_predict_with_a_chosen_version():
    loaded = []

    def load(run_id):
        loaded.append(run_id)
        return _model()

    with _client(_release("3"), load) as c:
        for _ in range(2):
            body = c.post("/predict", json={"text": "awful", "model_version": "1"}).json()
            assert body["model_version"] == "1" and body["champion"] is False
        assert loaded == ["run3", "run1"]  # the champion, then v1 once

        assert c.post("/predict", json={"text": "x", "model_version": "3"}).json()["champion"]


def test_unknown_version_is_404():
    with _client(_release("3")) as c:
        r = c.post("/predict", json={"text": "fun", "model_version": "99"})
        assert r.status_code == 404
        assert c.post("/predict", json={"text": "fun", "model_version": "v1"}).status_code == 422


def test_a_new_release_is_served_without_a_restart():
    releases = [_release("1")]
    loaded = []
    store = ModelStore(lambda: releases[-1], lambda r: loaded.append(r) or _model(), refresh_s=0)
    with TestClient(create_app(store)) as c:
        assert c.get("/health").json()["model_version"] == "1"
        releases.append(_release("2"))
        assert c.get("/health").json()["model_version"] == "2"
        assert loaded == ["run1", "run2"]


def test_the_release_is_not_reread_on_every_request():
    reads = []
    store = ModelStore(lambda: reads.append(1) or _release("1"), lambda r: _model(), refresh_s=60)
    with TestClient(create_app(store)) as c:
        for _ in range(5):
            c.get("/health")
    assert len(reads) == 1


def test_a_storage_error_keeps_the_loaded_model():
    reads = iter([_release("1")])  # later reads raise StopIteration
    store = ModelStore(lambda: next(reads), lambda r: _model(), refresh_s=0)
    with TestClient(create_app(store)) as c:
        assert c.post("/predict", json={"text": "great"}).json()["model_version"] == "1"


def test_models_and_overview_come_from_the_release():
    with _client(_release("1")) as c:
        assert c.get("/models").json()["versions"][0]["champion"] is True
        assert c.get("/overview").json() == {"days": []}


def test_before_the_first_release():
    with _client(None) as c:
        for path in ("/health", "/model-info"):
            assert c.get(path).status_code == 503
        # The dashboard can render "no data yet" from these.
        assert c.get("/models").json()["versions"] == []
        assert c.get("/overview").json()["days"] == []
        assert c.post("/predict", json={"text": "hello"}).status_code == 503


def test_rejects_empty_text():
    with _client(_release("1")) as c:
        assert c.post("/predict", json={"text": ""}).status_code == 422
