#!/bin/bash
# Bonus module: run OpenEvolve with a local open-weight model (Ollama + Gemma 3) entirely
# inside one compute allocation. No prompt, code or data leaves the cluster.
#SBATCH --job-name=openevolve_gemma
#SBATCH --partition=compute
#SBATCH --cpus-per-task=4
#SBATCH --mem=12G
#SBATCH --time=00:30:00
#SBATCH --output=/scratch/%u/logs/%x-%j.out

set -euo pipefail
: "${SCRATCH:?Run 'source scripts/workshop_env.sh' before submitting}"
: "${WORKSHOP_ROOT:?Run 'source scripts/workshop_env.sh' before submitting}"
export OMP_NUM_THREADS=1
export OPENBLAS_NUM_THREADS=1
export OPENAI_API_KEY="ollama"   # a dummy value: the local server needs no key

OLLAMA_MODELS=/opt/ollama/models ollama serve >"$SCRATCH/logs/ollama-${SLURM_JOB_ID}.log" 2>&1 &
OLLAMA_PID=$!
trap "kill ${OLLAMA_PID} 2>/dev/null || true" EXIT
sleep 4

cd "$WORKSHOP_ROOT"
openevolve-run \
  labs/bonus/openevolve/initial_program.py \
  labs/bonus/openevolve/evaluator.py \
  --config labs/bonus/openevolve/config_gemma_local.yaml \
  --output "$SCRATCH/openevolve_out_${SLURM_JOB_ID}"
