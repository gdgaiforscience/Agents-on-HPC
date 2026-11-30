#!/bin/bash
# What a coding agent writes when it has never seen this cluster: every line is a
# plausible guess, and it fails all 6 audit checks.
#SBATCH --job-name=kmer_all
#SBATCH --partition=standard_gpu
#SBATCH --array=1-100
#SBATCH --output=/home/researcher/kmer_%A_%a.out

module load bio/python-3.11-nonexistent
python3 ~/kmer_serial_messy.py --all
