"""Anti-pattern baseline: messy serial laptop script that fails badly on HPC.

Problems demonstrated:
1. Loops serially over all files on one core instead of using a Slurm job array.
2. Writes outputs into $HOME (~/kmer_outputs) with tiny per-kmer files.
3. Silently divides by zero / swallows corrupt FASTQ records instead of failing loudly.
"""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path


def process_all_serial(data_dir: Path, out_dir: Path, k: int = 6) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    for fq in sorted(data_dir.glob("*.fastq")):
        counts: Counter[str] = Counter()
        lines = fq.read_text(encoding="utf-8").splitlines()
        for seq in lines[1::4]:
            for i in range(max(0, len(seq) - k + 1)):
                kmer = seq[i : i + k]
                if set(kmer) <= {"A", "C", "G", "T"}:
                    counts[kmer] += 1
        # Anti-pattern: creates one file per sample in $HOME and silently hides 0-read failures
        (out_dir / f"{fq.stem}.txt").write_text(f"unique_kmers={len(counts)}\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-dir", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=Path.home() / "kmer_outputs")
    args = parser.parse_args()
    process_all_serial(args.data_dir, args.out)


if __name__ == "__main__":
    main()
