#!/usr/bin/env bash
# Tear down everything up.sh created, so nothing keeps billing.
# Pass --keep-bucket to keep data and model artifacts in GCS.
set -euo pipefail
cd "$(dirname "$0")/../.."
# shellcheck source=/dev/null
source infra/gcp/config.env
KEEP_BUCKET=${1:-}

g() { gcloud --project "$PROJECT" "$@"; }

echo "This deletes in project $PROJECT: Cloud Run sentiment-api and sentiment-web, VM $VM_NAME,"
echo "Artifact Registry repo $REPO, service accounts sentiment-vm and sentiment-api$([ "$KEEP_BUCKET" = --keep-bucket ] || echo ", bucket gs://$BUCKET and all its data")."
read -r -p "Type the project id to confirm: " answer
[ "$answer" = "$PROJECT" ] || { echo "Aborted."; exit 1; }

g run services delete sentiment-web --region "$REGION" --quiet || true
g run services delete sentiment-api --region "$REGION" --quiet || true
g compute instances delete "$VM_NAME" --zone "$ZONE" --quiet || true
g artifacts repositories delete "$REPO" --location "$REGION" --quiet || true
g iam service-accounts delete "sentiment-vm@${PROJECT}.iam.gserviceaccount.com" --quiet || true
g iam service-accounts delete "sentiment-api@${PROJECT}.iam.gserviceaccount.com" --quiet || true
if [ "$KEEP_BUCKET" != --keep-bucket ]; then
  g storage rm --recursive "gs://$BUCKET" || true
fi
echo "Done. Check the billing report in a day to confirm nothing is left."
