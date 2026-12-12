#!/usr/bin/env bash
# Forward the VM's UIs to localhost over SSH (nothing on the VM is public).
set -euo pipefail
cd "$(dirname "$0")/../.."
# shellcheck source=/dev/null
source infra/gcp/config.env
echo "Airflow http://localhost:8080  MLflow http://localhost:5000"
echo "Grafana http://localhost:3001  Prometheus http://localhost:9090   (Ctrl+C to stop)"
gcloud --project "$PROJECT" compute ssh "$VM_NAME" --zone "$ZONE" -- -N \
  -L 8080:localhost:8080 -L 5000:localhost:5000 -L 3001:localhost:3001 -L 9090:localhost:9090
