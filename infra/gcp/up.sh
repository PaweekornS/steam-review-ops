#!/usr/bin/env bash
# Provision the short-lived demo on GCP (ADR 0005). Idempotent: rerunning skips what exists.
# Usage: cp infra/gcp/config.env.example infra/gcp/config.env && edit && infra/gcp/up.sh
#
# Creates: GCS bucket, Artifact Registry repo, VM service account, VM (Airflow, MLflow,
# Prometheus, Grafana via docker compose), Cloud Run services sentiment-api and sentiment-web.
# Nothing on the VM is exposed publicly: reach its UIs through `infra/gcp/tunnel.sh`.
# Cloud Run reaches MLflow on the VM's internal IP through Direct VPC egress.
set -euo pipefail
cd "$(dirname "$0")/../.."
# shellcheck source=/dev/null
source infra/gcp/config.env

g() { gcloud --project "$PROJECT" "$@"; }
exists() { "$@" >/dev/null 2>&1; }

echo "== APIs"
g services enable compute.googleapis.com run.googleapis.com artifactregistry.googleapis.com \
  storage.googleapis.com

echo "== bucket gs://$BUCKET"
exists g storage buckets describe "gs://$BUCKET" ||
  g storage buckets create "gs://$BUCKET" --location "$REGION" --uniform-bucket-level-access

echo "== artifact registry $REPO"
exists g artifacts repositories describe "$REPO" --location "$REGION" ||
  g artifacts repositories create "$REPO" --location "$REGION" --repository-format docker

SA="sentiment-vm@${PROJECT}.iam.gserviceaccount.com"
echo "== service account $SA"
exists g iam service-accounts describe "$SA" ||
  g iam service-accounts create sentiment-vm --display-name "sentiment-ops VM"
g storage buckets add-iam-policy-binding "gs://$BUCKET" \
  --member "serviceAccount:$SA" --role roles/storage.objectAdmin >/dev/null

echo "== VM $VM_NAME"
if ! exists g compute instances describe "$VM_NAME" --zone "$ZONE"; then
  PG_PASS=$(openssl rand -hex 16)
  AF_PASS=$(openssl rand -hex 16)
  JWT=$(openssl rand -hex 32)
  GF_PASS=$(openssl rand -hex 12)
  STARTUP=$(cat <<EOF
#!/bin/bash
set -e
if ! command -v docker >/dev/null; then
  curl -fsSL https://get.docker.com | sh
fi
if [ ! -d /opt/sentiment-ops ]; then
  git clone --branch "$GIT_REF" "$GIT_URL" /opt/sentiment-ops
  cat > /opt/sentiment-ops/.env <<ENV
BUCKET=$BUCKET
POSTGRES_PASSWORD=$PG_PASS
AIRFLOW_DB_PASSWORD=$AF_PASS
AIRFLOW_JWT_SECRET=$JWT
GRAFANA_ADMIN_PASSWORD=$GF_PASS
ENV
  cp /opt/sentiment-ops/infra/prometheus/prometheus.yml /opt/sentiment-ops/infra/prometheus/prometheus.gcp.yml
fi
cd /opt/sentiment-ops
docker compose -f docker-compose.yml -f docker-compose.gcp.yml up -d --build \
  postgres mlflow airflow-db airflow-init airflow-apiserver airflow-scheduler \
  airflow-dag-processor prometheus grafana
EOF
)
  g compute instances create "$VM_NAME" --zone "$ZONE" --machine-type "$VM_MACHINE" \
    --image-family debian-12 --image-project debian-cloud --boot-disk-size 40GB \
    --service-account "$SA" --scopes cloud-platform \
    --metadata startup-script="$STARTUP"
  echo "Grafana admin password: $GF_PASS (also in /opt/sentiment-ops/.env on the VM)"
fi
VM_IP=$(g compute instances describe "$VM_NAME" --zone "$ZONE" \
  --format 'value(networkInterfaces[0].networkIP)')
echo "VM internal IP: $VM_IP"

echo "== images"
REG="${REGION}-docker.pkg.dev/${PROJECT}/${REPO}"
gcloud auth configure-docker "${REGION}-docker.pkg.dev" --quiet
TAG=$(git rev-parse --short HEAD)
docker build -f docker/app.Dockerfile -t "$REG/api:$TAG" .
docker build -t "$REG/web:$TAG" web
docker push "$REG/api:$TAG"
docker push "$REG/web:$TAG"

echo "== Cloud Run: sentiment-api"
# min=max=1 so Prometheus always scrapes the same instance (ADR 0006).
g run deploy sentiment-api --image "$REG/api:$TAG" --region "$REGION" \
  --allow-unauthenticated --port 8000 --memory 1Gi \
  --min-instances 1 --max-instances 1 \
  --network default --subnet default --vpc-egress private-ranges-only \
  --set-env-vars "MLFLOW_TRACKING_URI=http://${VM_IP}:5000,MLFLOW_DISABLE_AGENT_HINT=1"
API_URL=$(g run services describe sentiment-api --region "$REGION" --format 'value(status.url)')

echo "== Cloud Run: sentiment-web"
g run deploy sentiment-web --image "$REG/web:$TAG" --region "$REGION" \
  --allow-unauthenticated --port 3000 --max-instances 2 \
  --set-env-vars "API_URL=${API_URL}"
WEB_URL=$(g run services describe sentiment-web --region "$REGION" --format 'value(status.url)')

echo "== point Prometheus on the VM at the API"
API_HOST=${API_URL#https://}
g compute ssh "$VM_NAME" --zone "$ZONE" --command "
  until [ -d /opt/sentiment-ops ]; do sleep 10; done
  cd /opt/sentiment-ops
  sudo tee infra/prometheus/prometheus.gcp.yml >/dev/null <<YML
global:
  scrape_interval: 15s
scrape_configs:
  - job_name: sentiment-api
    scheme: https
    metrics_path: /metrics
    static_configs:
      - targets: ['${API_HOST}']
YML
  until sudo docker compose ps prometheus >/dev/null 2>&1; do sleep 10; done
  sudo docker compose -f docker-compose.yml -f docker-compose.gcp.yml restart prometheus
"

cat <<EOF

Done.
  Web:  $WEB_URL
  API:  $API_URL/docs
  UIs:  infra/gcp/tunnel.sh   (Airflow :8080, MLflow :5000, Grafana :3001, Prometheus :9090)
Next: seed data (docs/runbook.md), then tear down with infra/gcp/down.sh when finished.
EOF
