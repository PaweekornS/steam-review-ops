"""The serving release: what the API needs, as files under `<data_root>/serving/` (ADR 0012).

release.json           registry versions (one is the champion) and the dashboard overview
models/<run_id>/       a copy of each version's MLflow model directory

The pipeline writes it (publish.py) and the API only reads it, so the API works while MLflow
is switched off. Models are keyed by run id because version numbers restart with a new registry.
"""

import json
import tempfile

import fsspec
import mlflow


def serving_path(data_root: str, name: str) -> str:
    return f"{data_root.rstrip('/')}/serving/{name}"


def read_release(data_root: str) -> dict | None:
    """The current release, or None before the first one is published."""
    fs, path = fsspec.core.url_to_fs(serving_path(data_root, "release.json"))
    try:
        # cat_file, not open: gcsfs may size an opened file from a stale cached listing.
        return json.loads(fs.cat_file(path))
    except FileNotFoundError:
        return None


def champion_of(release: dict) -> dict:
    return next(v for v in release["versions"] if v["champion"])


def load_model(data_root: str, run_id: str):
    fs, path = fsspec.core.url_to_fs(serving_path(data_root, f"models/{run_id}"))
    with tempfile.TemporaryDirectory() as tmp:
        fs.get(f"{path}/", f"{tmp}/", recursive=True)
        return mlflow.sklearn.load_model(tmp)
