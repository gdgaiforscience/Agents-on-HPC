#!/usr/bin/env bash
set -euo pipefail

# Destroy the per-attendee Slurm cluster cleanly at the end of the workshop.
# Usage: bash gcp/teardown_student_cluster.sh [--dry-run]

DRY_RUN=false
if [[ "${1:-}" == "--dry-run" ]]; then
  DRY_RUN=true
fi

DEPLOYMENT_NAME="${DEPLOYMENT_NAME:-isc-slurm-student}"
PROJECT_ID="${GOOGLE_CLOUD_PROJECT:-example-project}"

echo "=== ISC 2027 Agents on HPC: Clean GCP Teardown ==="

if [[ "${DRY_RUN}" == "true" ]]; then
  echo "[DRY-RUN] Would run: gcluster destroy ${DEPLOYMENT_NAME} --auto-approve"
  echo "[DRY-RUN] Would verify 0 active VMs via: gcloud compute instances list --project=${PROJECT_ID} --filter=\"name~${DEPLOYMENT_NAME}\""
  exit 0
fi

PROJECT_ID="${GOOGLE_CLOUD_PROJECT:-$(gcloud config get-value project 2>/dev/null || true)}"
if [[ -z "${PROJECT_ID}" ]]; then
  echo "ERROR: No active GCP project set." >&2
  exit 1
fi

if [[ -d "${DEPLOYMENT_NAME}" ]]; then
  gcluster destroy "${DEPLOYMENT_NAME}" --auto-approve
else
  echo "Deployment directory '${DEPLOYMENT_NAME}' not found in current directory; checking active VMs..."
fi

echo "Verifying remaining instances matching '${DEPLOYMENT_NAME}':"
gcloud compute instances list --project="${PROJECT_ID}" --filter="name~${DEPLOYMENT_NAME}"
