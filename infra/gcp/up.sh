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

WORK=infra/gcp/.work # gitignored; holds generated passwords while the script runs
READY="gs://$BUCKET/deploy/ready"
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
grant sentiment-api roles/storage.objectViewer # the dashboard reads the lake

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

echo "== waiting for MLflow on the VM (first boot builds images, 10-20 minutes)"
for i in $(seq 1 90); do
  exists g storage objects describe "$READY" && break
  [ "$i" -lt 90 ] || { echo "The VM is not ready after 30 minutes. See its startup log:" >&2
    echo "  gcloud --project $PROJECT compute instances get-serial-port-output $VM_NAME --zone $ZONE" >&2
    exit 1; }
  sleep 20
done

echo "== Cloud Run: sentiment-api"
# min=max=1 so Prometheus always scrapes the same instance (ADR 0006). CPU stays on between
# requests because a background thread watches the champion alias.
g run deploy sentiment-api --image "$REG/api:$TAG" --region "$REGION" \
  --allow-unauthenticated --port 8000 --memory 2Gi \
  --min-instances 1 --max-instances 1 --no-cpu-throttling --service-account "$API_SA" \
  --network default --subnet default --vpc-egress private-ranges-only \
  --set-env-vars "DATA_ROOT=gs://${BUCKET}/data,MLFLOW_TRACKING_URI=http://${VM_IP}:5000,MLFLOW_DISABLE_AGENT_HINT=1"
API_URL=$(g run services describe sentiment-api --region "$REGION" --format 'value(status.url)')

echo "== Cloud Run: sentiment-web"
g run deploy sentiment-web --image "$REG/web:$TAG" --region "$REGION" \
  --allow-unauthenticated --port 3000 --max-instances 2 \
  --set-env-vars "API_URL=${API_URL}"
WEB_URL=$(g run services describe sentiment-web --region "$REGION" --format 'value(status.url)')

cat <<EOF

Done.
  Web:  $WEB_URL
  API:  $API_URL/docs
  UIs:  infra/gcp/tunnel.sh   (Airflow :8080, MLflow :5000, Grafana :3001, Prometheus :9090)
Next: seed data (docs/runbook.md), then tear down with infra/gcp/down.sh when finished.
EOF
