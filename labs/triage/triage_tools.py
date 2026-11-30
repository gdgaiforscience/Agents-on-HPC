"""Focused read-only and bounded-proposal tools for ADK job triage (Episode 8)."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

FIXTURE_PATH = Path(__file__).resolve().parent / "sweep_sacct_100.json"


def _load_telemetry(job_id: str = "48210") -> dict:
    if not FIXTURE_PATH.exists():
        from generate_sweep_telemetry import build_sweep_telemetry

        FIXTURE_PATH.write_text(json.dumps(build_sweep_telemetry(job_id), indent=2), encoding="utf-8")
    data = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    if str(data.get("job_id")) != str(job_id):
        raise ValueError(f"Unknown job_id '{job_id}'")
    return data


def fetch_sacct_summary(job_id: str = "48210") -> dict:
    """Summarize Slurm array task states, exit codes, and failing task IDs."""
    data = _load_telemetry(job_id)
    counts = Counter(t["state"] for t in data["tasks"])
    by_state: dict[str, list[int]] = {}
    for task in data["tasks"]:
        if task["state"] != "COMPLETED":
            by_state.setdefault(task["state"], []).append(task["task_id"])
    return {
        "job_id": job_id,
        "total_tasks": data["total_tasks"],
        "counts": dict(counts),
        "failed_task_ids_by_state": by_state,
    }


def tail_failed_logs(job_id: str, task_ids: list[int], max_lines: int = 20) -> dict:
    """Inspect bounded log tails for specific failed tasks (clamped to <= 50 lines)."""
    clamped = min(max_lines, 50)
    data = _load_telemetry(job_id)
    by_id = {t["task_id"]: t for t in data["tasks"]}
    logs = {}
    for tid in task_ids:
        row = by_id.get(int(tid))
        if not row:
            logs[str(tid)] = {"error": f"Task {tid} not found"}
        else:
            tail_lines = row["stderr_tail"].splitlines()[-clamped:]
            logs[str(tid)] = {
                "state": row["state"],
                "exit_code": row["exit_code"],
                "max_rss_mb": row["max_rss_mb"],
                "tail": "\n".join(tail_lines),
            }
    return {"job_id": job_id, "clamped_max_lines": clamped, "logs": logs}


def draft_resubmission_sbatch(
    job_id: str,
    task_ids: list[int],
    mem_gb: int,
    time_minutes: int,
    retry_attempt: int = 1,
    submit_immediately: bool = False,
) -> dict:
    """Draft a targeted, right-sized Slurm array script for retryable tasks only."""
    array_csv = ",".join(str(t) for t in sorted(task_ids))
    hh, mm = divmod(int(time_minutes), 60)
    script = (
        "#!/bin/bash\n"
        f"#SBATCH --job-name=retry_{job_id}\n"
        "#SBATCH --partition=compute\n"
        "#SBATCH --cpus-per-task=1\n"
        f"#SBATCH --array={array_csv}%5\n"
        f"#SBATCH --mem={mem_gb}G\n"
        f"#SBATCH --time={hh:02d}:{mm:02d}:00\n"
        "#SBATCH --output=/scratch/%u/logs/%x-%A_%a.out\n"
        "\n"
        "set -euo pipefail\n"
        'python3 "$WORKSHOP_ROOT/labs/pipeline/kmer_pipeline.py" \\\n'
        '  --manifest "$SCRATCH/fastq_data/manifest.tsv" \\\n'
        '  --output-dir "$SCRATCH/kmer_shards" --k 6\n'
    )
    return {
        "status": "DRAFT_READY_FOR_HUMAN_APPROVAL",
        "job_id": job_id,
        "retry_attempt": retry_attempt,
        "task_ids": sorted(task_ids),
        "mem_gb": mem_gb,
        "time_minutes": time_minutes,
        "submit_immediately": submit_immediately,
        "sbatch_script": script,
    }
