# Airflow with the project installed in its own venv (/opt/sentiment), so project
# dependencies never fight Airflow's pinned constraints. DAG tasks run there via
# @task.external_python.
FROM apache/airflow:3.4.1-python3.12

USER root
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:0.12 /uv /usr/local/bin/uv

ENV UV_PROJECT_ENVIRONMENT=/opt/sentiment UV_PYTHON_DOWNLOADS=never UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1 MLFLOW_DISABLE_AGENT_HINT=1
WORKDIR /opt/sentiment-src
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    VIRTUAL_ENV= uv sync --frozen --no-dev --extra gcs --no-install-project --python /usr/python/bin/python3.12
COPY src ./src
RUN --mount=type=cache,target=/root/.cache/uv \
    VIRTUAL_ENV= uv sync --frozen --no-dev --extra gcs --no-editable --python /usr/python/bin/python3.12 \
    && mkdir -p /data && chown -R airflow /data /opt/sentiment

USER airflow
WORKDIR /opt/airflow
