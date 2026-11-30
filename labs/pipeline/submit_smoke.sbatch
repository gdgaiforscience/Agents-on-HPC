#!/bin/bash
# Baseline smoke test: ONE array task on the warm debug node, before anything is scaled.
# This is the first-draft request a collaborator would hand you: generous and unmeasured.
#
# Slurm reads #SBATCH lines before any shell runs, so they cannot use $SCRATCH: the
# log path must be written out. In the file name, %x = job name and %A_%a = job_task.
# Episode 4 points the --output line at your own scratch directory.
#SBATCH --job-name=kmer_smoke
#SBATCH --partition=debug
#SBATCH --cpus-per-task=1
#SBATCH --mem=2G
#SBATCH --time=00:15:00
#SBATCH --array=1
#SBATCH --output=/scratch/%u/logs/%x-%A_%a.out

set -euo pipefail
: "${SCRATCH:?Run 'source scripts/workshop_env.sh' before submitting}"
: "${WORKSHOP_ROOT:?Run 'source scripts/workshop_env.sh' before submitting}"

python3 "$WORKSHOP_ROOT/labs/pipeline/kmer_pipeline.py" \
  --manifest "$SCRATCH/fastq_data/manifest.tsv" \
  --output-dir "$SCRATCH/kmer_shards" \
  --k 6
