"""Deterministic 100-task Slurm array sacct + log fixture for the Episode 8 triage step.

The numbers are simulated from a fixed seed to look like a production-scale sweep.
They are not a recording of a real run.
"""

from __future__ import annotations

import json
import random
from pathlib import Path


OOM_IDS = {12, 29, 47, 63, 78, 94}
TIMEOUT_IDS = {19, 55, 83}
INPUT_ERROR_IDS = {17, 42, 88}


def build_sweep_telemetry(job_id: str = "48210", seed: int = 42) -> dict:
    """Generate realistic 100-task array telemetry with 88 COMPLETED, 6 OOM, 3 TIMEOUT, 3 INPUT_ERROR."""
    rng = random.Random(seed)
    tasks: list[dict] = []

    for idx in range(1, 101):
        if idx in OOM_IDS:
            size_mb = round(rng.uniform(320.0, 460.0), 1)
            tasks.append(
                {
                    "task_id": idx,
                    "sample_id": f"sample_{idx:03d}",
                    "fastq_mb": size_mb,
                    "state": "OUT_OF_MEMORY",
                    "exit_code": "0:125",
                    "max_rss_mb": 2048,
                    "req_mem_mb": 2048,
                    "elapsed_min": round(rng.uniform(3.2, 6.4), 2),
                    "timelimit_min": 15.0,
                    "stderr_tail": (
                        f"Loading sample_{idx:03d}.fastq (jumbo sample, {size_mb} MB)...\n"
                        "slurmstepd: error: Detected 1 oom_kill event in StepId=48210_"
                        f"{idx}.batch. Exceeded job memory limit (2048M)."
                    ),
                }
            )
        elif idx in TIMEOUT_IDS:
            tasks.append(
                {
                    "task_id": idx,
                    "sample_id": f"sample_{idx:03d}",
                    "fastq_mb": round(rng.uniform(180.0, 240.0), 1),
                    "state": "TIMEOUT",
                    "exit_code": "0:15",
                    "max_rss_mb": rng.randint(1220, 1510),
                    "req_mem_mb": 2048,
                    "elapsed_min": 15.02,
                    "timelimit_min": 15.0,
                    "stderr_tail": (
                        f"Processing long-read sample_{idx:03d}.fastq (78% complete)...\n"
                        f"slurmstepd: error: *** JOB 48210_{idx} CANCELLED AT 00:15:01 DUE TO TIME LIMIT ***"
                    ),
                }
            )
        elif idx in INPUT_ERROR_IDS:
            reason = (
                "INPUT_ERROR: Empty FASTQ file 'sample_017.fastq'."
                if idx == 17
                else f"INPUT_ERROR: Malformed FASTQ record in 'sample_{idx:03d}.fastq'."
            )
            tasks.append(
                {
                    "task_id": idx,
                    "sample_id": f"sample_{idx:03d}",
                    "fastq_mb": 0.0 if idx == 17 else 0.2,
                    "state": "FAILED",
                    "exit_code": "2:0",
                    "max_rss_mb": 48,
                    "req_mem_mb": 2048,
                    "elapsed_min": 0.05,
                    "timelimit_min": 15.0,
                    "stderr_tail": f"{reason}\nExiting cleanly with code 2 (non-retryable input fault).",
                }
            )
        else:
            size_mb = round(rng.uniform(18.0, 75.0), 1)
            rss_mb = int(280 + size_mb * 10.5 + rng.randint(-20, 35))
            elapsed = round(0.6 + size_mb * 0.075 + rng.uniform(-0.1, 0.25), 2)
            tasks.append(
                {
                    "task_id": idx,
                    "sample_id": f"sample_{idx:03d}",
                    "fastq_mb": size_mb,
                    "state": "COMPLETED",
                    "exit_code": "0:0",
                    "max_rss_mb": rss_mb,
                    "req_mem_mb": 2048,
                    "elapsed_min": elapsed,
                    "timelimit_min": 15.0,
                    "shannon_entropy_bits": round(rng.uniform(11.1, 11.95), 3),
                    "stderr_tail": f"[OK] sample_{idx:03d} -> shard_{idx:04d}.json",
                }
            )

    return {"job_id": job_id, "partition": "compute", "total_tasks": 100, "tasks": tasks}


def main() -> None:
    out_path = Path(__file__).resolve().parent / "sweep_sacct_100.json"
    out_path.write_text(json.dumps(build_sweep_telemetry(), indent=2), encoding="utf-8")
    print(f"Wrote 100-task telemetry fixture to {out_path}")


if __name__ == "__main__":
    main()
