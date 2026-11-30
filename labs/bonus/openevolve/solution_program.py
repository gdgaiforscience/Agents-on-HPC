"""Reference evolved vectorized 2-bit NumPy k-mer counter (bonus B1)."""

from __future__ import annotations

import numpy as np


# EVOLVE-BLOCK-START
_BASE_LUT = np.full(256, 255, dtype=np.uint8)
_BASE_LUT[ord("A")] = 0
_BASE_LUT[ord("C")] = 1
_BASE_LUT[ord("G")] = 2
_BASE_LUT[ord("T")] = 3

# Precompute canonical 6-mer strings once (4^6 = 4096 entries) for fast dict materialization
_KMER6_STRINGS = [
    "".join("ACGT"[(idx >> (2 * (5 - pos))) & 3] for pos in range(6))
    for idx in range(4096)
]


def count_kmers(sequences: list[str], k: int = 6) -> dict[str, int]:
    """L2-cache-friendly 2-bit rolling bit-shift k-mer counter in single-thread NumPy."""
    if not sequences:
        return {}
    # Join reads with sentinel 'N' so windows never span across two distinct reads
    joined = "N".join(sequences).encode("ascii")
    n = len(joined)
    if n < k:
        return {}

    codes = _BASE_LUT[np.frombuffer(joined, dtype=np.uint8)]
    is_base = codes < 4
    win_len = n - k + 1

    dtype = np.uint16 if k <= 8 else np.uint32
    valid_win = is_base[:win_len].copy()
    hashes = codes[:win_len].astype(dtype)
    for offset in range(1, k):
        sl = slice(offset, win_len + offset)
        valid_win &= is_base[sl]
        hashes = (hashes << 2) | codes[sl]

    hist = np.bincount(hashes[valid_win], minlength=4**k)
    nonzero_idx = np.flatnonzero(hist)
    nonzero_counts = hist[nonzero_idx].tolist()

    if k == 6:
        return {_KMER6_STRINGS[idx]: cnt for idx, cnt in zip(nonzero_idx.tolist(), nonzero_counts)}

    alphabet = "ACGT"
    return {
        "".join(alphabet[(idx >> (2 * (k - 1 - pos))) & 3] for pos in range(k)): cnt
        for idx, cnt in zip(nonzero_idx.tolist(), nonzero_counts)
    }
# EVOLVE-BLOCK-END
