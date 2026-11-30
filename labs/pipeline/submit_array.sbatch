#!/bin/bash
# Throttled 100-task array: one scheduler request, at most 10 tasks running at once (%10).
# --mem and --time start as the same first-draft guess as in submit_smoke.sbatch;
# Episode 7 carries over the values that Episode 6 measured and verified.
#
# The --output path must be written out (see submit_smoke.sbatch), and its directory
# must exist before you submit: Slurm does not create it, and the task dies without a log.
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

if command -v apptainer >/dev/null 2>&1 && [[ -f "$SCRATCH/kmer.sif" ]]; then
  # Containerized run: the image's runscript starts kmer_pipeline.py.
  echo "runtime: apptainer image $SCRATCH/kmer.sif"
  apptainer run --bind "$SCRATCH" "$SCRATCH/kmer.sif" \
    --manifest "$SCRATCH/fastq_data/manifest.tsv" \
    --output-dir "$SCRATCH/kmer_shards" \
    --k 6
else
  echo "runtime: $(command -v python3) (no container image at $SCRATCH/kmer.sif)"
  python3 "$WORKSHOP_ROOT/labs/pipeline/kmer_pipeline.py" \
    --manifest "$SCRATCH/fastq_data/manifest.tsv" \
    --output-dir "$SCRATCH/kmer_shards" \
    --k 6
fi
