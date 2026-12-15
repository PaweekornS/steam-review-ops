"""Prediction service (FR-13..15). Serves the champion or any other version of the published
release (ADR 0012); exposes Prometheus metrics and read-only summaries for the web dashboard."""

import json
import logging
import threading
import time
from collections import OrderedDict
from collections.abc import Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest
from pydantic import BaseModel, Field

from sentiment_ops.config import get_settings
from sentiment_ops.features import clean_text
from sentiment_ops.registry import CHAMPION, MODEL_NAME
from sentiment_ops.serving import champion_of, load_model, read_release
from sentiment_ops.train import LABELS

log = logging.getLogger("sentiment_ops.api")

REQUESTS = Counter("http_requests_total", "HTTP requests", ["path", "method", "status"])
LATENCY = Histogram(
    "http_request_duration_seconds", "HTTP request latency", ["path"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5),
)
PREDICTIONS = Counter("predictions_total", "Predictions by label", ["label", "model_version"])
CONFIDENCE = Histogram("prediction_confidence", "Confidence of the predicted label",
                       buckets=(0.5, 0.6, 0.7, 0.8, 0.9, 0.95, 0.99, 1.0))
MODEL_READY = Gauge("model_ready", "1 when a champion model is loaded")
CHAMPION_VERSION = Gauge("champion_version", "Registry version of the loaded champion")

REFRESH_S = 15
CACHE_SIZE = 3


class ModelStore:
    """The published release: the champion in memory, other versions loaded on request.

    The release is re-read during requests, at most every REFRESH_S, instead of by a background
    thread: on Cloud Run an instance has no CPU between requests (ADR 0012). Prometheus scrapes
    count as requests, so a promotion is normally picked up before a visitor asks for it.
    """

    def __init__(
        self,
        read: Callable[[], dict | None] | None = None,
        load: Callable[[str], object] | None = None,
        refresh_s: float = REFRESH_S,
        cache_size: int = CACHE_SIZE,
    ):
        root = get_settings().data_root
        self._read = read or (lambda: read_release(root))
        self._load = load or (lambda run_id: load_model(root, run_id))
        self._refresh_s = refresh_s
        self._checked_at = float("-inf")
        self._refreshing = threading.Lock()
        self._cache: OrderedDict[str, object] = OrderedDict()
        self._cache_size = cache_size
        self._cache_lock = threading.Lock()
        # (release, champion model), replaced together so they always match.
        self._current: tuple[dict, object] | None = None

    def release(self) -> dict | None:
        """The current release; None until one is published and its champion is loaded."""
        current = self._refreshed()
        return current[0] if current else None

    def _refreshed(self) -> tuple[dict, object] | None:
        # One request refreshes; the others keep using what is loaded.
        if self._refreshing.acquire(blocking=False):
            try:
                if time.monotonic() - self._checked_at >= self._refresh_s:
                    self._refresh()
                    self._checked_at = time.monotonic()
            finally:
                self._refreshing.release()
        return self._current

    def _refresh(self) -> None:
        try:
            new = self._read()
            if new is None:
                log.info("no release published yet")
                return
            champion = champion_of(new)
            if self._current and champion["run_id"] == champion_of(self._current[0])["run_id"]:
                model = self._current[1]
            else:
                model = self._load(champion["run_id"])
                log.info("loaded champion version %s", champion["version"])
        except Exception:
            # A storage error must not take down an API that already has a model.
            log.exception("could not refresh the release")
            return
        self._current = new, model
        MODEL_READY.set(1)
        CHAMPION_VERSION.set(int(champion["version"]))

    def get(self, version: str | None) -> tuple[object, dict] | None:
        """(model, version record) for a version, or for the champion when it is None.

        None while nothing is loaded; KeyError when the version is not in the release.
        """
        current = self._refreshed()
        if current is None:
            return None
        release, champion_model = current
        champion = champion_of(release)
        if version is None or version == champion["version"]:
            return champion_model, champion
        record = next((v for v in release["versions"] if v["version"] == version), None)
        if record is None:
            raise KeyError(version)
        run_id = record["run_id"]
        with self._cache_lock:
            if run_id in self._cache:
                self._cache.move_to_end(run_id)
                return self._cache[run_id], record
        model = self._load(run_id)
        with self._cache_lock:
            self._cache[run_id] = model
            while len(self._cache) > self._cache_size:
                self._cache.popitem(last=False)
        return model, record


class PredictRequest(BaseModel):
    text: str = Field(min_length=1, max_length=5000)
    model_version: str | None = Field(default=None, pattern=r"^[0-9]+$")


class PredictResponse(BaseModel):
    label: str
    confidence: float
    positive_probability: float
    model_version: str
    champion: bool


def create_app(store: ModelStore | None = None) -> FastAPI:
    store = store or ModelStore()

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        MODEL_READY.set(0)
        store.release()  # load before the first request arrives
        yield

    app = FastAPI(title="Steam review sentiment", lifespan=lifespan)

    @app.middleware("http")
    async def metrics_middleware(request: Request, call_next):
        start = time.perf_counter()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
            return response
        finally:
            route = request.scope.get("route")
            path = route.path if route else "unmatched"
            if path != "/metrics":
                REQUESTS.labels(path, request.method, str(status)).inc()
                LATENCY.labels(path).observe(time.perf_counter() - start)

    @app.get("/health")
    def health():
        release = store.release()
        if release is None:
            return Response(json.dumps({"status": "loading"}), 503, media_type="application/json")
        return {"status": "ok", "model_version": champion_of(release)["version"]}

    @app.get("/model-info")
    def model_info():
        release = store.release()
        if release is None:
            raise HTTPException(503, "no model is published yet; retry shortly")
        return {"name": MODEL_NAME, "alias": CHAMPION, **champion_of(release)}

    @app.get("/models")
    def models():
        release = store.release()
        return {"name": MODEL_NAME, "versions": release["versions"] if release else []}

    @app.get("/overview")
    def pipeline_overview():
        release = store.release()
        if release:
            return release["overview"]
        s = get_settings()
        return {"days": [], "games": [],
                "thresholds": {"f1": s.f1_threshold, "drift": s.drift_threshold}}

    @app.post("/predict", response_model=PredictResponse)
    def predict(req: PredictRequest):
        try:
            found = store.get(req.model_version)
        except KeyError:
            raise HTTPException(404, f"model version {req.model_version} not found") from None
        if found is None:
            raise HTTPException(503, "no model is published yet; retry shortly")
        model, record = found
        version = record["version"]
        start = time.perf_counter()
        p_pos = float(model.predict_proba([clean_text(req.text)])[0][1])
        label = LABELS[int(p_pos >= 0.5)]
        confidence = max(p_pos, 1 - p_pos)
        PREDICTIONS.labels(label, version).inc()
        CONFIDENCE.observe(confidence)
        log.info(json.dumps({
            "event": "prediction", "model_version": version, "label": label,
            "positive_probability": round(p_pos, 4), "text_chars": len(req.text),
            "latency_ms": round((time.perf_counter() - start) * 1000, 2),
        }))
        return PredictResponse(label=label, confidence=round(confidence, 4),
                               positive_probability=round(p_pos, 4), model_version=version,
                               champion=record["champion"])

    @app.get("/metrics")
    def metrics():
        store.release()  # scrapes keep the champion fresh between visitors
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    return app


logging.basicConfig(level=logging.INFO, format="%(message)s")
app = create_app()
