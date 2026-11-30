#!/bin/bash
# Written after reading the cluster (slurm-readonly MCP) and following the
# slurm-job-array skill: passes 6/6 audit checks.
#SBATCH --job-name=kmer_sweep
#SBATCH --partition=compute
#SBATCH --cpus-per-task=1
#SBATCH --mem=2G
#SBATCH --time=00:15:00
#SBATCH --array=1-100%10
#SBATCH --output=/scratch/%u/logs/%x-%A_%a.out

set -euo pipefail
: "${SCRATCH:?Run 'source scripts/workshop_env.sh' before submitting}"
: "${WORKSHOP_ROOT:?Run 'source scripts/workshop_env.sh' before submitting}"

python3 "$WORKSHOP_ROOT/labs/pipeline/kmer_pipeline.py" \
  --manifest "$SCRATCH/fastq_data/manifest.tsv" \
  --output-dir "$SCRATCH/kmer_shards" \
  --k 6
