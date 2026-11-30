"""Cluster-ready job-array worker for k-mer profiling of one FASTQ sample.

Reads its task number from --task-id or the scheduler (SLURM_ARRAY_TASK_ID, or
PBS_ARRAY_INDEX on PBS), validates the FASTQ records strictly, exits with code 2 on
corrupt or empty input (so triage never blindly retries it), and writes one compact
JSON shard that also records how long the task ran and how much memory it used.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import math
import os
import resource
import sys
import time
from collections import Counter
from pathlib import Path


def parse_fastq_sequences(fastq_path: Path) -> list[str]:
    """Validate 4-line FASTQ format and return uppercase read sequences."""
    if not fastq_path.exists():
        raise ValueError(f"INPUT_ERROR: FASTQ file not found: {fastq_path}")
    text = fastq_path.read_text(encoding="utf-8")
    if not text.strip():
        raise ValueError(f"INPUT_ERROR: Empty FASTQ file '{fastq_path.name}'.")

    lines = text.splitlines()
    if len(lines) % 4 != 0:
        raise ValueError(
            f"INPUT_ERROR: Truncated FASTQ '{fastq_path.name}' ({len(lines)} lines, not divisible by 4)."
        )

    sequences: list[str] = []
    for i in range(0, len(lines), 4):
        header, seq, plus, qual = lines[i : i + 4]
        if not header.startswith("@"):
            raise ValueError(f"INPUT_ERROR: Malformed header at line {i + 1} in '{fastq_path.name}'.")
        if not plus.startswith("+"):
            raise ValueError(f"INPUT_ERROR: Missing '+' quality separator at line {i + 3} in '{fastq_path.name}'.")
        if len(seq) != len(qual):
            raise ValueError(f"INPUT_ERROR: Seq/quality length mismatch at record {i // 4} in '{fastq_path.name}'.")
        sequences.append(seq.strip().upper())
    return sequences


def load_kernel(kernel_file: Path):
    """Load count_kmers(sequences, k) from another file, for example an OpenEvolve result."""
    spec = importlib.util.spec_from_file_location("kmer_kernel", kernel_file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.count_kmers


def count_kmers_and_entropy(sequences: list[str], k: int = 6, kernel=None) -> dict:
    """Compute exact k-mer frequency distribution and Shannon entropy (bits).

    `kernel` is an optional replacement for the counting loop: a function
    count_kmers(sequences, k) that returns {kmer: count} (see the bonus module).
    """
    if kernel is not None:
        counts = kernel(sequences, k)
    else:
        counts: Counter[str] = Counter()
        valid = {"A", "C", "G", "T"}
        for seq in sequences:
            limit = len(seq) - k + 1
            for i in range(max(0, limit)):
                kmer = seq[i : i + k]
                if set(kmer) <= valid:
                    counts[kmer] += 1

    total = sum(counts.values())
    entropy = 0.0
    for c in sorted(counts.values()):  # fixed order, so the result does not depend on read order
        p = c / total
        entropy -= p * math.log2(p)

    top_5 = sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:5]  # ties broken alphabetically
    return {
        "n_reads": len(sequences),
        "total_kmers": total,
        "unique_kmers": len(counts),
        "shannon_entropy_bits": round(entropy, 4),
        "top_5_kmers": top_5,
    }


def lookup_manifest_row(manifest_path: Path, task_id: int) -> dict[str, str]:
    """Find the manifest row matching the 1-based array task_id."""
    lines = manifest_path.read_text(encoding="utf-8").splitlines()
    headers = lines[0].split("\t")
    for line in lines[1:]:
        parts = line.split("\t")
        row = dict(zip(headers, parts))
        if int(row["task_id"]) == task_id:
            return row
    raise ValueError(f"task_id={task_id} not found in {manifest_path}")


def peak_rss_mb() -> float:
    """Peak resident memory of this process in MB."""
    status = Path("/proc/self/status")
    if status.exists():  # Linux: the kernel's high-water mark for this process
        for line in status.read_text().splitlines():
            if line.startswith("VmHWM:"):
                return int(line.split()[1]) / 1024
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 2**20  # macOS reports bytes


def main() -> None:
    parser = argparse.ArgumentParser(description="Process one FASTQ sample from a job array.")
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--task-id", type=int, default=None)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--k", type=int, default=6)
    parser.add_argument("--kernel-file", type=Path, default=None,
                        help="Python file defining count_kmers(sequences, k), used instead of the built-in loop")
    args = parser.parse_args()
    started = time.perf_counter()

    scheduler_index = os.environ.get("SLURM_ARRAY_TASK_ID") or os.environ.get("PBS_ARRAY_INDEX") or "0"
    task_id = args.task_id or int(scheduler_index)
    if task_id <= 0:
        print("ERROR: Specify --task-id or run inside a job array (SLURM_ARRAY_TASK_ID / PBS_ARRAY_INDEX).", file=sys.stderr)
        sys.exit(1)

    row = lookup_manifest_row(args.manifest, task_id)
    try:
        seqs = parse_fastq_sequences(Path(row["fastq_path"]))
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(2)

    kernel = load_kernel(args.kernel_file) if args.kernel_file else None
    summary = count_kmers_and_entropy(seqs, k=args.k, kernel=kernel)
    summary["task_id"] = task_id
    summary["sample_id"] = row["sample_id"]
    summary["k"] = args.k
    summary["elapsed_s"] = round(time.perf_counter() - started, 3)
    summary["peak_rss_mb"] = round(peak_rss_mb(), 1)

    args.output_dir.mkdir(parents=True, exist_ok=True)
    out_file = args.output_dir / f"shard_{task_id:04d}.json"
    out_file.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(
        f"[OK] {row['sample_id']} -> {out_file} ({summary['n_reads']} reads, "
        f"H={summary['shannon_entropy_bits']} bits, peak {summary['peak_rss_mb']} MB, {summary['elapsed_s']} s)"
    )


if __name__ == "__main__":
    main()
