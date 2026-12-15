FROM python:3.12-slim
RUN pip install --no-cache-dir "mlflow==3.18.1" "psycopg[binary]>=3.2" "gcsfs" "google-cloud-storage"
EXPOSE 5000
