"""Prediction service (FR-13..15). Serves the MLflow champion or any registered version;
exposes Prometheus metrics and read-only summaries for the web dashboard."""

import json
import logging
import threading
import time
from collections import OrderedDict
from collections.abc import Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass, field

import mlflow
from fastapi import FastAPI, HTTPException, Request, Response
from mlflow import MlflowClient
from mlflow.exceptions import MlflowException
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest
from pydantic import BaseModel, Field

from sentiment_ops.config import get_settings
from sentiment_ops.features import clean_text
from sentiment_ops.registry import CHAMPION, MODEL_NAME, champion_version, list_versions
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

WATCH_S = 15
CACHE_SIZE = 3


@dataclass
class LoadedModel:
    model: object
    version: str
    tags: dict[str, str] = field(default_factory=dict)


def load_champion_version() -> LoadedModel:
    mv = MlflowClient().get_model_version_by_alias(MODEL_NAME, CHAMPION)
    return _load(mv)


def load_version(version: str) -> LoadedModel:
    return _load(MlflowClient().get_model_version(MODEL_NAME, version))


def _load(mv) -> LoadedModel:
    model = mlflow.sklearn.load_model(f"models:/{MODEL_NAME}/{mv.version}")
    return LoadedModel(model, str(mv.version), dict(mv.tags))


class ModelHolder:
    """Serves the champion and, on request, other registered versions.

    A background thread loads the champion once one exists and reloads it when the
    `champion` alias moves, so a retrain needs no API restart. Other versions load on
    first use and stay in a small LRU cache.
    """

    def __init__(self, loader=None, version_loader=None, probe=None, cache_size=CACHE_SIZE):
        self._loader = loader or load_champion_version
        self._version_loader = version_loader or load_version
        self._probe = probe or champion_version
        self._cache: OrderedDict[str, LoadedModel] = OrderedDict()
        self._cache_size = cache_size
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self.current: LoadedModel | None = None

    def try_load(self) -> bool:
        try:
            self.current = self._loader()
        except MlflowException as e:
            log.info("no champion yet: %s", e)
            return False
        MODEL_READY.set(1)
        CHAMPION_VERSION.set(int(self.current.version))
        log.info("loaded champion version %s", self.current.version)
        return True

    def refresh(self) -> None:
        """Load the champion if missing, or reload it when the alias has moved."""
        if self.current is None:
            self.try_load()
            return
        try:
            latest = self._probe()
        except MlflowException:
            return
        if latest is not None and latest != self.current.version:
            self.try_load()

    def watch_in_background(self) -> None:
        def run():
            while not self._stop.wait(WATCH_S):
                self.refresh()
        threading.Thread(target=run, daemon=True).start()

    def get(self, version: str | None) -> LoadedModel | None:
        """The champion when version is None, else that version (MlflowException if unknown)."""
        champion = self.current
        if version is None or (champion is not None and version == champion.version):
            return champion
        with self._lock:
            if version in self._cache:
                self._cache.move_to_end(version)
                return self._cache[version]
        loaded = self._version_loader(version)
        with self._lock:
            self._cache[version] = loaded
            while len(self._cache) > self._cache_size:
                self._cache.popitem(last=False)
        return loaded

    def stop(self) -> None:
        self._stop.set()


def ttl_cache(fn: Callable[[], object], seconds: float) -> Callable[[], object]:
    """Memoize a zero-argument function for `seconds`; the dashboard calls it on every view."""
    state: dict = {"at": float("-inf"), "value": None}

    def cached():
        now = time.monotonic()
        if now - state["at"] > seconds:
            state["value"], state["at"] = fn(), now
        return state["value"]
    return cached


def _overview() -> dict:
    from sentiment_ops.overview import build_overview  # imports the pipeline lazily
    return build_overview(get_settings())


class PredictRequest(BaseModel):
    text: str = Field(min_length=1, max_length=5000)
    model_version: str | None = Field(default=None, pattern=r"^[0-9]+$")


class PredictResponse(BaseModel):
    label: str
    confidence: float
    positive_probability: float
    model_version: str
    champion: bool


def create_app(
    holder: ModelHolder | None = None,
    versions: Callable[[], list[dict]] = list_versions,
    overview: Callable[[], dict] = _overview,
) -> FastAPI:
    holder = holder or ModelHolder()
    versions = ttl_cache(versions, 15)
    overview = ttl_cache(overview, 60)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        MODEL_READY.set(0)
        holder.try_load()
        holder.watch_in_background()
        yield
        holder.stop()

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
        if holder.current is None:
            return Response(json.dumps({"status": "loading"}), 503, media_type="application/json")
        return {"status": "ok", "model_version": holder.current.version}

    @app.get("/model-info")
    def model_info():
        m = holder.current
        if m is None:
            raise HTTPException(503, "model is loading; retry shortly")
        return {"name": MODEL_NAME, "alias": CHAMPION, "version": m.version, "tags": m.tags}

    @app.get("/models")
    def models():
        return {"name": MODEL_NAME, "versions": versions()}

    @app.get("/overview")
    def pipeline_overview():
        return overview()

    @app.post("/predict", response_model=PredictResponse)
    def predict(req: PredictRequest):
        try:
            m = holder.get(req.model_version)
        except MlflowException:
            raise HTTPException(404, f"model version {req.model_version} not found") from None
        if m is None:
            raise HTTPException(503, "model is loading; retry shortly")
        start = time.perf_counter()
        p_pos = float(m.model.predict_proba([clean_text(req.text)])[0][1])
        label = LABELS[int(p_pos >= 0.5)]
        confidence = max(p_pos, 1 - p_pos)
        PREDICTIONS.labels(label, m.version).inc()
        CONFIDENCE.observe(confidence)
        log.info(json.dumps({
            "event": "prediction", "model_version": m.version, "label": label,
            "positive_probability": round(p_pos, 4), "text_chars": len(req.text),
            "latency_ms": round((time.perf_counter() - start) * 1000, 2),
        }))
        is_champion = holder.current is not None and m.version == holder.current.version
        return PredictResponse(label=label, confidence=round(confidence, 4),
                               positive_probability=round(p_pos, 4), model_version=m.version,
                               champion=is_champion)

    @app.get("/metrics")
    def metrics():
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    return app


logging.basicConfig(level=logging.INFO, format="%(message)s")
app = create_app()
