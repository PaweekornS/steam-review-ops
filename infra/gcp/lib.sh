# shellcheck shell=bash
# Shared by up.sh and vm.sh; source it from the repo root.
# shellcheck source=/dev/null
source infra/gcp/config.env

# The VM's startup script writes this object once MLflow answers.
READY="gs://$BUCKET/deploy/ready"

g() { gcloud --project "$PROJECT" "$@"; }
exists() { "$@" >/dev/null 2>&1; }

wait_for_vm() {
  for _ in $(seq 1 90); do
    exists g storage objects describe "$READY" && return
    sleep 20
  done
  echo "The VM is not ready after 30 minutes. See its startup log:" >&2
  echo "  gcloud --project $PROJECT compute instances get-serial-port-output $VM_NAME --zone $ZONE" >&2
  return 1
}
