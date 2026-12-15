#!/usr/bin/env bash
# Switch the VM (Airflow, MLflow, Prometheus, Grafana) on or off. The website and the API stay
# up either way (ADR 0012). A stopped VM costs only its disk and keeps its data.
# Usage: infra/gcp/vm.sh start|stop|status
set -euo pipefail
cd "$(dirname "$0")/../.."
# shellcheck source=infra/gcp/lib.sh
source infra/gcp/lib.sh

case "${1:-}" in
  start)
    g storage rm "$READY" >/dev/null 2>&1 || true
    g compute instances start "$VM_NAME" --zone "$ZONE"
    echo "Waiting for the services (a few minutes)"
    wait_for_vm
    echo "Ready. UIs: infra/gcp/tunnel.sh. Days missed while it was off need a backfill of"
    echo "steam_daily (docs/runbook.md). Stop it again with: infra/gcp/vm.sh stop"
    ;;
  stop)
    g compute instances stop "$VM_NAME" --zone "$ZONE"
    echo "Stopped. steam_daily does not run until the next start."
    ;;
  status)
    g compute instances describe "$VM_NAME" --zone "$ZONE" --format 'value(status)'
    ;;
  *)
    echo "Usage: infra/gcp/vm.sh start|stop|status" >&2
    exit 2
    ;;
esac
