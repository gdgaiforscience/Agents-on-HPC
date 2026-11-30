"""Baseline pure-Python k-mer counter for OpenEvolve optimization (bonus B1)."""

from __future__ import annotations

import random


# EVOLVE-BLOCK-START
def count_kmers(sequences: list[str], k: int = 6) -> dict[str, int]:
    """Count exact k-mers over valid {A, C, G, T} windows across all sequences."""
    counts: dict[str, int] = {}
    valid = {"A", "C", "G", "T"}
    for seq in sequences:
        n = len(seq)
        if n < k:
            continue
        for i in range(n - k + 1):
            kmer = seq[i : i + k]
            if (
                kmer[0] in valid
                and kmer[1] in valid
                and kmer[2] in valid
                and kmer[3] in valid
                and kmer[4] in valid
                and kmer[5] in valid
                if k == 6
                else all(ch in valid for ch in kmer)
            ):
                counts[kmer] = counts.get(kmer, 0) + 1
    return counts
# EVOLVE-BLOCK-END


# Fixed invariants outside EVOLVE-BLOCK (cannot be modified when enforce_evolve_blocks: true)
def generate_benchmark_sequences(n_reads: int = 1200, read_len: int = 120, seed: int = 42) -> list[str]:
    """Deterministically generate synthetic DNA reads including occasional N bases."""
    rng = random.Random(seed)
    alphabet = ("A", "C", "G", "T", "N")
    weights = (0.26, 0.23, 0.24, 0.25, 0.02)
    return ["".join(rng.choices(alphabet, weights=weights, k=read_len)) for _ in range(n_reads)]


def reference_count_kmers(sequences: list[str], k: int = 6) -> dict[str, int]:
    """Simple reference oracle for unit testing."""
    counts: dict[str, int] = {}
    valid = {"A", "C", "G", "T"}
    for seq in sequences:
        for i in range(max(0, len(seq) - k + 1)):
            kmer = seq[i : i + k]
            if set(kmer) <= valid:
                counts[kmer] = counts.get(kmer, 0) + 1
    return counts
