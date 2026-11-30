"""Check k-mer shards against the manifest: the deterministic "Verify" step.

    python3 labs/pipeline/check_results.py                  # every task in the manifest
    python3 labs/pipeline/check_results.py --tasks 1        # only task 1
    python3 labs/pipeline/check_results.py --quarantine jobs/quarantine.tsv
    python3 labs/pipeline/check_results.py --compare before.json after.json

Paths default to $SCRATCH/fastq_data/manifest.tsv and $SCRATCH/kmer_shards.

A shard is VALID when it exists, parses, has every expected field, names the sample
the manifest assigns to that task, and reports the same number of reads as the input
FASTQ file has records (counted here independently, as lines / 4). That shows the
result is complete and belongs to the right input. It does not re-derive the k-mer
counts: the unit tests in tests/ do that.

Exit code 0 means every expected task has a valid shard or is quarantined.
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
from pathlib import Path

SCIENCE_FIELDS = ("task_id", "sample_id", "k", "n_reads", "total_kmers", "unique_kmers",
                  "shannon_entropy_bits", "top_5_kmers")


def parse_tasks(spec: str) -> list[int]:
    """'1-100' or '12,29,47' -> list of task numbers."""
    tasks: list[int] = []
    for part in spec.split(","):
        low, _, high = part.partition("-")
        tasks.extend(range(int(low), int(high or low) + 1))
    return tasks


def count_fastq_records(fastq_path: Path) -> int:
    """Records in a FASTQ file, counted independently of the worker: lines / 4."""
    with fastq_path.open("rb") as fh:
        lines = sum(chunk.count(b"\n") for chunk in iter(lambda: fh.read(1 << 20), b""))
    return lines // 4


def load_shard(path: Path, sample_id: str, fastq_path: Path) -> dict | None:
    """Return the shard if it is valid (see the module docstring), else None."""
    if not path.exists():
        return None
    try:
        shard = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None
    complete = all(field in shard for field in SCIENCE_FIELDS)
    if complete and shard["sample_id"] == sample_id and shard["n_reads"] == count_fastq_records(fastq_path) > 0:
        return shard
    return None


def compare(path_a: Path, path_b: Path) -> int:
    a, b = (json.loads(p.read_text(encoding="utf-8")) for p in (path_a, path_b))
    different = [f for f in SCIENCE_FIELDS if a.get(f) != b.get(f)]
    if different:
        for field in different:
            print(f"  DIFFERENT {field}: {a.get(field)!r} != {b.get(field)!r}")
        print("RESULT: SCIENCE CHANGED")
        return 1
    print(f"  identical: {', '.join(SCIENCE_FIELDS)}")
    for field in ("elapsed_s", "peak_rss_mb"):
        print(f"  {field:<12}: {a.get(field)} -> {b.get(field)}  (allowed to differ)")
    print("RESULT: IDENTICAL SCIENCE")
    return 0


def main() -> None:
    scratch = Path(os.environ.get("SCRATCH", "."))
    parser = argparse.ArgumentParser(description="Verify k-mer shards against the manifest.")
    parser.add_argument("--manifest", type=Path, default=scratch / "fastq_data" / "manifest.tsv")
    parser.add_argument("--shards", type=Path, default=scratch / "kmer_shards")
    parser.add_argument("--tasks", default=None, help="tasks to expect, e.g. 1 or 1-100 or 12,29 (default: all)")
    parser.add_argument("--quarantine", type=Path, default=None,
                        help="TSV of task_id, sample_id, reason for inputs that must not be retried")
    parser.add_argument("--compare", nargs=2, type=Path, metavar=("A", "B"),
                        help="compare the science fields of two shards and exit")
    args = parser.parse_args()

    if args.compare:
        sys.exit(compare(*args.compare))

    rows = [line.split("\t") for line in args.manifest.read_text(encoding="utf-8").splitlines()[1:]]
    samples = {int(row[0]): (row[1], Path(row[2])) for row in rows}
    expected = parse_tasks(args.tasks) if args.tasks else sorted(samples)

    quarantined: set[int] = set()
    if args.quarantine and args.quarantine.exists():
        for line in args.quarantine.read_text(encoding="utf-8").splitlines():
            first = line.split("\t")[0].strip()
            if first.isdigit():
                quarantined.add(int(first))

    valid = {t: s for t in expected if (s := load_shard(args.shards / f"shard_{t:04d}.json", *samples[t]))}
    set_aside = [t for t in expected if t in quarantined and t not in valid]
    missing = [t for t in expected if t not in valid and t not in quarantined]

    print(f"=== Result check: {len(expected)} expected task(s) ===")
    print("  (valid = complete shard for the right sample, read count equal to the input file's)")
    print(f"  valid shards       : {len(valid)}")
    print(f"  quarantined        : {len(set_aside)}" + (f"  -> tasks {','.join(map(str, set_aside))}" if set_aside else ""))
    print(f"  missing or invalid : {len(missing)}" + (f"  -> tasks {','.join(map(str, missing))}" if missing else ""))
    if valid:
        shards = list(valid.values())
        top = max(shards, key=lambda s: s["shannon_entropy_bits"])
        entropies = [s["shannon_entropy_bits"] for s in shards]
        print(f"  reads processed    : {sum(s['n_reads'] for s in shards):,}")
        print(f"  entropy (bits)     : {min(entropies):.4f} .. {max(entropies):.4f}  (highest: {top['sample_id']})")
        measured = [s for s in shards if "peak_rss_mb" in s]
        if measured:
            peaks = [s["peak_rss_mb"] for s in measured]
            biggest = max(measured, key=lambda s: s["peak_rss_mb"])
            print(f"  peak memory (MB)   : median {statistics.median(peaks):.1f}, max {max(peaks):.1f} (task {biggest['task_id']})")
            times = [s["elapsed_s"] for s in measured]
            print(f"  run time (s)       : median {statistics.median(times):.2f}, max {max(times):.2f}")
    note = f" ({len(set_aside)} quarantined, not processed)" if set_aside and not missing else ""
    print("RESULT: " + ("COMPLETE" if not missing else "INCOMPLETE") + note)
    sys.exit(0 if not missing else 1)


if __name__ == "__main__":
    main()
