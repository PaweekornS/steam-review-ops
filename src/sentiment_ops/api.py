"""Prediction service (FR-13..15). Loads the MLflow champion; exposes Prometheus metrics."""

import json
import logging
import threading
import time
from contextlib import asynccontextmanager
from dataclasses import dataclass, field

import mlflow
from fastapi import FastAPI, HTTPException, Request, Response
from mlflow import MlflowClient
from mlflow.exceptions import MlflowException
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest
from pydantic import BaseModel, Field

from sentiment_ops.features import clean_text
from sentiment_ops.registry import CHAMPION, MODEL_NAME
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

RETRY_S = 15


@dataclass
class LoadedModel:
    model: object
    version: str
    tags: dict[str, str] = field(default_factory=dict)


class ModelHolder:
    """Holds the champion; a background thread retries until one exists in the registry."""

    def __init__(self, loader=None):
        self._loader = loader or load_champion_version
        self.current: LoadedModel | None = None
        self._stop = threading.Event()

    def try_load(self) -> bool:
        try:
            self.current = self._loader()
        except MlflowException as e:
            log.info("no champion yet: %s", e)
            return False
        MODEL_READY.set(1)
        log.info("loaded champion version %s", self.current.version)
        return True

    def load_in_background(self) -> None:
        def run():
            while not self._stop.is_set() and not self.try_load():
                self._stop.wait(RETRY_S)
        threading.Thread(target=run, daemon=True).start()

    def stop(self) -> None:
        self._stop.set()


def load_champion_version() -> LoadedModel:
    mv = MlflowClient().get_model_version_by_alias(MODEL_NAME, CHAMPION)
    model = mlflow.sklearn.load_model(f"models:/{MODEL_NAME}/{mv.version}")
    return LoadedModel(model, str(mv.version), dict(mv.tags))


class PredictRequest(BaseModel):
    text: str = Field(min_length=1, max_length=5000)


class PredictResponse(BaseModel):
    label: str
    confidence: float
    positive_probability: float
    model_version: str


def create_app(holder: ModelHolder | None = None) -> FastAPI:
    holder = holder or ModelHolder()

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        MODEL_READY.set(0)
        if not holder.try_load():
            holder.load_in_background()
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

    def require_model() -> LoadedModel:
        if holder.current is None:
            raise HTTPException(503, "model is loading; retry shortly")
        return holder.current

    @app.get("/health")
    def health():
        if holder.current is None:
            return Response(json.dumps({"status": "loading"}), 503, media_type="application/json")
        return {"status": "ok", "model_version": holder.current.version}

    @app.get("/model-info")
    def model_info():
        m = require_model()
        return {"name": MODEL_NAME, "alias": CHAMPION, "version": m.version, "tags": m.tags}

    @app.post("/predict", response_model=PredictResponse)
    def predict(req: PredictRequest):
        m = require_model()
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
        return PredictResponse(label=label, confidence=round(confidence, 4),
                               positive_probability=round(p_pos, 4), model_version=m.version)

    @app.get("/metrics")
    def metrics():
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    return app


logging.basicConfig(level=logging.INFO, format="%(message)s")
app = create_app()
