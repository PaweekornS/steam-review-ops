"""Publish the MLflow registry and the dashboard overview as a serving release (ADR 0012).

Last step of `steam_daily` and of the bootstrap. Run it by hand after moving the champion
alias in MLflow: `python -m sentiment_ops.publish`.
"""

import json
import logging
import tempfile

import fsspec
import mlflow

from sentiment_ops.config import Settings, get_settings
from sentiment_ops.overview import build_overview
from sentiment_ops.registry import MODEL_NAME, list_versions
from sentiment_ops.serving import champion_of, read_release, serving_path

log = logging.getLogger(__name__)


def publish(s: Settings) -> dict | None:
    """Copy models that are not published yet, then replace release.json.

    The order matters: a release never names a model that is not fully there. Returns None
    and changes nothing when the registry has no champion.
    """
    versions = list_versions()
    if not any(v["champion"] for v in versions):
        log.warning("no champion in the registry; nothing published")
        return None

    previous = read_release(s.data_root)
    published = {v["run_id"] for v in previous["versions"]} if previous else set()
    for v in versions:
        if v["run_id"] not in published:
            _copy_model(s, v["version"], v["run_id"])
            published.add(v["run_id"])

    release = {"versions": versions, "overview": build_overview(s)}
    fs, path = fsspec.core.url_to_fs(serving_path(s.data_root, "release.json"))
    fs.pipe_file(path, json.dumps(release).encode())
    log.info("published %d versions, champion v%s", len(versions),
             champion_of(release)["version"])
    return release


def _copy_model(s: Settings, version: str, run_id: str) -> None:
    fs, path = fsspec.core.url_to_fs(serving_path(s.data_root, f"models/{run_id}"))
    fs.makedirs(path, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        mlflow.artifacts.download_artifacts(f"models:/{MODEL_NAME}/{version}", dst_path=tmp)
        fs.put(f"{tmp}/", f"{path}/", recursive=True)
    log.info("copied model v%s (%s)", version, run_id)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    publish(get_settings())
