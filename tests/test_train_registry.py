import mlflow
import pandas as pd
import pytest
from sklearn.pipeline import Pipeline

from sentiment_ops.features import clean_text, prepare
from sentiment_ops.registry import (
    CHAMPION,
    MODEL_NAME,
    list_versions,
    load_champion,
    register_and_maybe_promote,
)
from sentiment_ops.train import candidates, fit_features, log_pipeline, train_and_log

POS = ["great game love it", "amazing fun worth it", "best game ever", "เกมสนุกมาก คุ้มค่า"]
NEG = ["terrible waste of money", "boring and broken", "worst game refund", "เกมแย่มาก ไม่คุ้ม"]


def _frame(n: int) -> pd.DataFrame:
    texts = (POS + NEG) * n
    labels = ([1] * len(POS) + [0] * len(NEG)) * n
    return pd.DataFrame({"text": texts, "label": labels, "language": "english"})


@pytest.fixture
def tracking(tmp_path):
    mlflow.set_tracking_uri(f"sqlite:///{tmp_path.as_posix()}/mlflow.db")
    mlflow.set_experiment("test")
    yield
    mlflow.set_tracking_uri(None)


def test_clean_text_strips_bbcode_and_urls():
    assert clean_text("[b]Good[/b] see https://x.y  [spoiler]end[/spoiler]") == "Good see end"


def test_prepare_drops_short_and_maps_label():
    raw = pd.DataFrame({
        "review_id": ["1", "2"], "app_id": [1, 1], "language": ["english"] * 2,
        "timestamp_created": [1, 2], "review": ["ok game", "."], "voted_up": [True, False],
    })
    out = prepare(raw)
    assert out["review_id"].tolist() == ["1"] and out["label"].tolist() == [1]


def test_first_model_becomes_champion_and_worse_one_does_not(tracking):
    train, holdout = _frame(20), _frame(3)
    best = train_and_log(train, holdout, tags={"t": "1"})
    first = register_and_maybe_promote(best, holdout, tags={})
    assert first.promoted and first.champion_f1 is None
    assert load_champion().predict_proba(["love it"]).shape == (1, 2)

    # Same data again: equal F1 is not strictly better, so the alias stays put.
    again = register_and_maybe_promote(best, holdout, tags={})
    assert not again.promoted
    alias = mlflow.MlflowClient().get_model_version_by_alias(MODEL_NAME, CHAMPION)
    assert str(alias.version) == first.version


@pytest.mark.parametrize("name", list(candidates()))
def test_every_candidate_survives_the_registry_round_trip(tracking, name):
    df = _frame(20)
    features, x = fit_features(df["text"].tolist())
    pipe = Pipeline([("features", features), ("clf", candidates()[name].fit(x, df["label"]))])
    with mlflow.start_run():
        uri = log_pipeline(pipe)
    texts = ["love it", "boring refund"]
    loaded = mlflow.sklearn.load_model(uri).predict_proba(texts)
    assert loaded.tolist() == pytest.approx(pipe.predict_proba(texts))


def test_every_candidate_is_logged_but_only_the_winner_is_saved(tracking):
    best = train_and_log(_frame(20), _frame(3), tags={})
    runs = mlflow.search_runs(search_all_experiments=True)
    assert set(runs["params.model"]) == set(candidates())
    assert runs["metrics.macro_f1"].max() == best.metrics["macro_f1"]
    saved = [r for r in runs["run_id"]
             if mlflow.MlflowClient().get_run(r).outputs.model_outputs]
    assert saved == [best.run_id]


def test_list_versions_reports_data_and_metrics(tracking):
    train, holdout = _frame(20), _frame(3)
    best = train_and_log(train, holdout, tags={})
    register_and_maybe_promote(best, holdout, tags={"train_start": "2026-12-01"})
    register_and_maybe_promote(best, holdout, tags={})

    versions = list_versions()
    assert [v["version"] for v in versions] == ["2", "1"]
    assert [v["champion"] for v in versions] == [False, True]
    v1 = versions[1]
    assert v1["n_train"] == len(train) and v1["n_holdout"] == len(holdout)
    assert v1["train_start"] == "2026-12-01"
    assert 0 <= v1["metrics"]["macro_f1"] <= 1
