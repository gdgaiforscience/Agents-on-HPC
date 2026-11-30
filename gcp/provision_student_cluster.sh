#!/usr/bin/env bash
set -euo pipefail

# Provision an isolated per-attendee on-demand Slurm cluster on Google Cloud.
# Run from Google Cloud Shell: bash gcp/provision_student_cluster.sh [--dry-run]

DRY_RUN=false
if [[ "${1:-}" == "--dry-run" ]]; then
  DRY_RUN=true
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BLUEPRINT="${SCRIPT_DIR}/student-slurm-cluster.yaml"
DEPLOYMENT_NAME="${DEPLOYMENT_NAME:-isc-slurm-student}"
PREFERRED_REGIONS=("europe-west4" "europe-west3" "us-central1")
REGION="${GCP_REGION:-europe-west4}"
ZONE="${GCP_ZONE:-${REGION}-a}"

echo "=== ISC 2027 Agents on HPC: On-Demand GCP Slurm Provisioner ==="

if [[ "${DRY_RUN}" == "true" ]]; then
  echo "[DRY-RUN] Blueprint: ${BLUEPRINT}"
  echo "[DRY-RUN] Preferred regions: ${PREFERRED_REGIONS[*]}"
  echo "[DRY-RUN] Required APIs: compute.googleapis.com iam.googleapis.com iap.googleapis.com oslogin.googleapis.com aiplatform.googleapis.com"
  echo "[DRY-RUN] Would run: gcluster create ${BLUEPRINT} --vars project_id=<PROJECT>,region=${REGION},zone=${ZONE},deployment_name=${DEPLOYMENT_NAME}"
  echo "[DRY-RUN] Would run: gcluster deploy ${DEPLOYMENT_NAME} --auto-approve"
  echo "[DRY-RUN] Connect command: gcloud compute ssh ${DEPLOYMENT_NAME}-login-001 --zone=${ZONE} --tunnel-through-iap"
  exit 0
fi

PROJECT_ID="${GOOGLE_CLOUD_PROJECT:-$(gcloud config get-value project 2>/dev/null || true)}"
if [[ -z "${PROJECT_ID}" ]]; then
  echo "ERROR: No active GCP project found. Run: gcloud config set project YOUR_PROJECT_ID" >&2
  exit 1
fi

echo "[1/5] Enabling required Google Cloud APIs on project '${PROJECT_ID}'..."
gcloud services enable \
  compute.googleapis.com \
  iam.googleapis.com \
  iap.googleapis.com \
  oslogin.googleapis.com \
  aiplatform.googleapis.com \
  --project="${PROJECT_ID}"

echo "[2/5] Checking Cluster Toolkit (gcluster)..."
if ! command -v gcluster >/dev/null 2>&1; then
  TOOLKIT_DIR="${HOME}/cluster-toolkit"
  if [[ ! -d "${TOOLKIT_DIR}" ]]; then
    git clone --depth 1 https://github.com/GoogleCloudPlatform/cluster-toolkit.git "${TOOLKIT_DIR}"
  fi
  (cd "${TOOLKIT_DIR}" && make)
  export PATH="${TOOLKIT_DIR}:${PATH}"
fi

echo "[3/5] Compiling blueprint for region ${REGION} (${ZONE})..."
rm -rf "${DEPLOYMENT_NAME}"
gcluster create "${BLUEPRINT}" \
  --vars "project_id=${PROJECT_ID},region=${REGION},zone=${ZONE},deployment_name=${DEPLOYMENT_NAME}"

echo "[4/5] Deploying Slurm cluster (usually 3-4 minutes)..."
gcluster deploy "${DEPLOYMENT_NAME}" --auto-approve

echo "[5/5] Cluster ready! Connect via IAP tunnel (zero public IP needed):"
echo "  gcloud compute ssh ${DEPLOYMENT_NAME}-login-001 --project=${PROJECT_ID} --zone=${ZONE} --tunnel-through-iap"
