#!/usr/bin/env bash
# Provision the demo on GCP (ADR 0005, 0012). Idempotent: rerunning skips what exists.
# Usage: cp infra/gcp/config.env.example infra/gcp/config.env && edit && infra/gcp/up.sh
#
# Creates: GCS bucket, Artifact Registry repo, VM service account, VM (Airflow, MLflow,
# Prometheus, Grafana via docker compose), Cloud Run services sentiment-api and sentiment-web.
# Nothing on the VM is exposed publicly: reach its UIs through `infra/gcp/tunnel.sh`.
# Cloud Run reads models and dashboard data from the bucket, so the VM can be off
# (`infra/gcp/vm.sh stop`) while the site stays up.
set -euo pipefail
cd "$(dirname "$0")/../.."
# shellcheck source=infra/gcp/lib.sh
source infra/gcp/lib.sh

WORK=infra/gcp/.work # gitignored; holds generated passwords while the script runs
mkdir -p "$WORK"
trap 'rm -rf "$WORK"' EXIT
[ -z "$(git status --porcelain)" ] ||
  echo "Note: uncommitted changes reach Cloud Run but not the VM, which gets the last commit."

echo "== APIs"
g services enable compute.googleapis.com run.googleapis.com artifactregistry.googleapis.com \
  storage.googleapis.com iam.googleapis.com cloudresourcemanager.googleapis.com

echo "== bucket gs://$BUCKET"
exists g storage buckets describe "gs://$BUCKET" ||
  g storage buckets create "gs://$BUCKET" --location "$REGION" --uniform-bucket-level-access

echo "== artifact registry $REPO"
exists g artifacts repositories describe "$REPO" --location "$REGION" ||
  g artifacts repositories create "$REPO" --location "$REGION" --repository-format docker

API_SA="sentiment-api@${PROJECT}.iam.gserviceaccount.com"
SA="sentiment-vm@${PROJECT}.iam.gserviceaccount.com"
# grant <account> <role>: create the service account and give it access to the bucket.
grant() {
  exists g iam service-accounts describe "$1@${PROJECT}.iam.gserviceaccount.com" ||
    g iam service-accounts create "$1"
  # A new account takes a few seconds to become visible to IAM.
  for _ in 1 2 3 4 5 6; do
    g storage buckets add-iam-policy-binding "gs://$BUCKET" \
      --member "serviceAccount:$1@${PROJECT}.iam.gserviceaccount.com" --role "$2" >/dev/null && return
    sleep 10
  done
  echo "Could not grant $2 to $1" >&2
  return 1
}
echo "== service accounts"
grant sentiment-vm roles/storage.objectAdmin
grant sentiment-api roles/storage.objectViewer # the API reads the published release

# Known before the service exists, so the VM can be configured in one go.
PROJECT_NUMBER=$(g projects describe "$PROJECT" --format 'value(projectNumber)')
API_HOST="sentiment-api-${PROJECT_NUMBER}.${REGION}.run.app"

echo "== VM $VM_NAME"
if ! exists g compute instances describe "$VM_NAME" --zone "$ZONE"; then
  # The VM gets the committed source through the bucket, so the repo can stay private.
  git -c core.autocrlf=false archive --format=tar.gz -o "$WORK/source.tar.gz" HEAD
  g storage cp "$WORK/source.tar.gz" "gs://$BUCKET/deploy/source.tar.gz"
  g storage rm "$READY" >/dev/null 2>&1 || true

  GF_PASS=$(openssl rand -hex 12)
  # Passed as a file: Git Bash rewrites "/bin/bash" when it is part of an argument.
  cat > "$WORK/startup.sh" <<EOF
#!/bin/bash
set -e
if ! command -v docker >/dev/null; then
  curl -fsSL https://get.docker.com | sh
fi
if [ ! -f /opt/sentiment-ops/.env ]; then
  mkdir -p /opt/sentiment-ops
  gcloud storage cat "gs://$BUCKET/deploy/source.tar.gz" | tar -xz -C /opt/sentiment-ops
  cat > /opt/sentiment-ops/infra/prometheus/prometheus.gcp.yml <<YML
global:
  scrape_interval: 15s
scrape_configs:
  - job_name: sentiment-api
    scheme: https
    metrics_path: /metrics
    static_configs:
      - targets: ['$API_HOST']
YML
  cat > /opt/sentiment-ops/.env <<ENV
COMPOSE_FILE=docker-compose.yml:docker-compose.gcp.yml
BUCKET=$BUCKET
POSTGRES_PASSWORD=$(openssl rand -hex 16)
AIRFLOW_DB_PASSWORD=$(openssl rand -hex 16)
AIRFLOW_JWT_SECRET=$(openssl rand -hex 32)
GRAFANA_ADMIN_PASSWORD=$GF_PASS
ENV
fi
cd /opt/sentiment-ops
docker compose up -d --build \
  postgres mlflow airflow-db airflow-init airflow-apiserver airflow-scheduler \
  airflow-dag-processor prometheus grafana
until curl -fs http://localhost:5000/health >/dev/null; do sleep 5; done
echo ready | gcloud storage cp - "$READY"
EOF
  g compute instances create "$VM_NAME" --zone "$ZONE" --machine-type "$VM_MACHINE" \
    --image-family debian-12 --image-project debian-cloud --boot-disk-size 40GB \
    --service-account "$SA" --scopes cloud-platform \
    --metadata-from-file "startup-script=$WORK/startup.sh"
  echo "Grafana admin password: $GF_PASS (also in /opt/sentiment-ops/.env on the VM)"
fi

echo "== images"
REG="${REGION}-docker.pkg.dev/${PROJECT}/${REPO}"
gcloud auth configure-docker "${REGION}-docker.pkg.dev" --quiet
TAG=$(git rev-parse --short HEAD)
docker build -f docker/app.Dockerfile -t "$REG/api:$TAG" .
docker build -t "$REG/web:$TAG" web
docker push "$REG/api:$TAG"
docker push "$REG/web:$TAG"

echo "== Cloud Run: sentiment-api"
# At most one instance, so Prometheus always scrapes the same one (ADR 0006). None when idle,
# and CPU is billed only during requests (ADR 0012).
g run deploy sentiment-api --image "$REG/api:$TAG" --region "$REGION" \
  --allow-unauthenticated --port 8000 --memory 2Gi \
  --min-instances 0 --max-instances 1 --cpu-throttling --cpu-boost --service-account "$API_SA" \
  --set-env-vars "DATA_ROOT=gs://${BUCKET}/data,MLFLOW_DISABLE_AGENT_HINT=1"
API_URL=$(g run services describe sentiment-api --region "$REGION" --format 'value(status.url)')

echo "== Cloud Run: sentiment-web"
g run deploy sentiment-web --image "$REG/web:$TAG" --region "$REGION" \
  --allow-unauthenticated --port 3000 --min-instances 0 --max-instances 2 \
  --set-env-vars "API_URL=${API_URL}"
WEB_URL=$(g run services describe sentiment-web --region "$REGION" --format 'value(status.url)')

echo "== waiting for the VM (first boot builds images, 10-20 minutes)"
wait_for_vm

cat <<EOF

Done.
  Web:  $WEB_URL
  API:  $API_URL/docs
  UIs:  infra/gcp/tunnel.sh   (Airflow :8080, MLflow :5000, Grafana :3001, Prometheus :9090)
Next: seed data (docs/runbook.md). The VM costs money while it runs: infra/gcp/vm.sh stop
keeps the site up without it, infra/gcp/down.sh deletes everything.
EOF
