"""Generate a realistic, slightly messy 100-sample synthetic marine FASTQ dataset.

Most samples are small. Six "jumbo" samples are deep-sequenced and several hundred
times larger, three hold longer reads, one file is empty and two are malformed. The
size skew is what makes memory planning interesting once the sweep is scaled up.
"""

from __future__ import annotations

import argparse
import random
from pathlib import Path


JUMBO_IDS = {12, 29, 47, 63, 78, 94}
LONG_READ_IDS = {19, 55, 83}
EMPTY_ID = 17
CORRUPT_IDS = {42, 88}
JUMBO_READS = 180_000  # about 46 MB per file; the worker needs about 175 MB to process one


def _random_seq(rng: random.Random, length: int, gc_bias: float) -> str:
    at_prob = (1.0 - gc_bias) / 2.0
    gc_prob = gc_bias / 2.0
    weights = [at_prob, gc_prob, gc_prob, at_prob, 0.01]
    return "".join(rng.choices("ACGTN", weights=weights, k=length))


def write_dataset(output_dir: Path, n_samples: int = 100, seed: int = 42, jumbo_reads: int = JUMBO_READS) -> Path:
    """Create n_samples FASTQ files plus manifest.tsv with intentional edge cases."""
    output_dir.mkdir(parents=True, exist_ok=True)
    rng = random.Random(seed)
    manifest_rows = ["task_id\tsample_id\tfastq_path\tsize_class"]

    for idx in range(1, n_samples + 1):
        sample_id = f"sample_{idx:03d}"
        fq_path = output_dir / f"{sample_id}.fastq"

        # Three files are broken. The manifest still calls them "normal": whoever wrote
        # the manifest did not know, and the pipeline has to find out.
        if idx == EMPTY_ID:
            fq_path.write_text("", encoding="utf-8")
            size_class = "normal"
        elif idx == 42:
            # Missing '+' separator line
            fq_path.write_text("@read_1\nACGTACGTACGT\nIIIIIIIIIIII\n", encoding="utf-8")
            size_class = "normal"
        elif idx == 88:
            # Missing '@' header prefix
            fq_path.write_text("read_bad_header\nACGTACGTACGT\n+\nIIIIIIIIIIII\n", encoding="utf-8")
            size_class = "normal"
        else:
            if idx in JUMBO_IDS:
                n_reads, read_len, size_class = jumbo_reads, 120, "jumbo"
            elif idx in LONG_READ_IDS:
                n_reads, read_len, size_class = 2200, 260, "long_read"
            else:
                n_reads, read_len, size_class = rng.randint(180, 420), 100, "normal"

            gc_bias = rng.uniform(0.38, 0.62)
            qual = "I" * read_len
            with fq_path.open("w", encoding="utf-8") as fh:
                for r in range(n_reads):
                    fh.write(f"@{sample_id}_read_{r}\n{_random_seq(rng, read_len, gc_bias)}\n+\n{qual}\n")

        manifest_rows.append(f"{idx}\t{sample_id}\t{fq_path.resolve()}\t{size_class}")

    manifest_path = output_dir / "manifest.tsv"
    manifest_path.write_text("\n".join(manifest_rows) + "\n", encoding="utf-8")
    return manifest_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate the synthetic 100-sample FASTQ sweep.")
    parser.add_argument("--output-dir", type=Path, default=Path("/tmp/isc_fastq_data"))
    parser.add_argument("--n-samples", type=int, default=100)
    parser.add_argument("--jumbo-reads", type=int, default=JUMBO_READS,
                        help="reads in each jumbo sample (lower it for a quick, small dataset)")
    args = parser.parse_args()

    manifest = write_dataset(args.output_dir, n_samples=args.n_samples, jumbo_reads=args.jumbo_reads)
    total_mb = sum(p.stat().st_size for p in args.output_dir.glob("*.fastq")) / 2**20
    print(f"Generated {args.n_samples} FASTQ files ({total_mb:.0f} MB) + manifest at {manifest}")


if __name__ == "__main__":
    main()
