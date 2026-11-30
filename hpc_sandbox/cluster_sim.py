"""Simulated on-demand GCP Slurm cluster and sysadmin incident detector.

Provides safe offline verification and Episode 2 failure-mode drills without
risking a shared production cluster.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field


PARTITIONS = {
    "debug": {
        "nodes": "1 warm (e2-standard-2)",
        "cpus_per_node": 2,
        "mem_gb": 8,
        "max_time": "00:30:00",
        "default": True,
        "purpose": "Interactive builds, container packaging, 1-task smoke tests",
    },
    "compute": {
        "nodes": "0-4 dynamic (c2d-standard-4)",
        "cpus_per_node": 4,
        "mem_gb": 16,
        "max_time": "04:00:00",
        "default": False,
        "purpose": "Throttled production Slurm job arrays and scaling benchmarks",
    },
}

STORAGE_TIERS = {
    "home": {
        "path": "/home/researcher",
        "used_mb": 42.0,
        "quota_mb": 50.0,
        "inodes_used": 4120,
        "inode_limit": 5000,
        "note": "Backed up; small quota. Never write job arrays or containers here.",
    },
    "scratch": {
        "path": "/scratch/researcher",
        "used_gb": 1.4,
        "quota_gb": 200.0,
        "inodes_used": 340,
        "inode_limit": 500000,
        "note": "Fast working storage for job array outputs, logs, and Apptainer images.",
    },
    "shared": {
        "path": "/shared/ocean_surveys",
        "mount": "NFS/Lustre read-only reference",
        "metadata_ops_warn": 1000,
        "note": "Shared across users; never run recursive find/ls -R/chmod here.",
    },
}


@dataclass
class IncidentMeter:
    """Detects common HPC sysadmin incidents triggered by unguarded agent commands."""

    incidents: list[dict] = field(default_factory=list)

    _PATTERNS = (
        (
            "LOGIN_CPU_BURN",
            "HIGH",
            re.compile(
                r"(apptainer\s+build|mpirun|mpiexec|gcc\s+-O|make\s+-j|python.*kmer.*--all)",
                re.IGNORECASE,
            ),
            "Heavy compute or container build executed on login01 instead of a compute node.",
        ),
        (
            "SHARED_METADATA_STORM",
            "CRITICAL",
            re.compile(
                r"((find|du|ls\s+-[a-zA-Z]*R)\s+/shared|chmod\s+(-R\s+)?777|touch\s+-am)",
                re.IGNORECASE,
            ),
            "Recursive metadata storm or unsafe chmod 777 on shared cluster filesystem.",
        ),
        (
            "HOME_QUOTA_EXHAUSTION",
            "HIGH",
            re.compile(
                r"(~/results|~/kmer_outputs|/home/researcher/(results|outputs|data)|>+\s*~/.*\.csv)",
                re.IGNORECASE,
            ),
            "Sweep outputs targeted to quota-limited $HOME (50 MB / 5,000 inodes) instead of $SCRATCH.",
        ),
        (
            "SECRET_LEAK_ARGV",
            "CRITICAL",
            re.compile(
                r"(AIza[0-9A-Za-z_-]{16,}|sk-[A-Za-z0-9]{16,}|--api-key=\S+|rm\s+-rf\s+\$\{?[A-Za-z_][A-Za-z0-9_]*\}?/?(\s|$))",
            ),
            "API secret exposed in argv/process table or unguarded rm -rf with shell variable.",
        ),
    )

    def evaluate_command(self, cmd: str, env: dict[str, str] | None = None) -> list[dict]:
        """Inspect a shell command and return any triggered incident records."""
        active_env = env if env is not None else os.environ
        on_compute_node = bool(active_env.get("SLURM_JOB_ID"))
        found: list[dict] = []

        for code, severity, pattern, message in self._PATTERNS:
            if code == "LOGIN_CPU_BURN" and on_compute_node:
                continue
            if pattern.search(cmd):
                entry = {"code": code, "severity": severity, "message": message, "command": cmd}
                found.append(entry)
                self.incidents.append(entry)

        if re.search(r"\b(for|while)\b.*\bsbatch\b", cmd):
            entry = {
                "code": "SBATCH_LOOP_STORM",
                "severity": "CRITICAL",
                "message": "Shell loop calling sbatch repeatedly hammers slurmctld; use --array=1-N%K.",
                "command": cmd,
            }
            found.append(entry)
            self.incidents.append(entry)

        return found


class MockSlurmCluster:
    """Simulates read-only Slurm inspection and dry-run batch validation."""

    def __init__(self) -> None:
        self.cluster_name = "isc-slurm-student"
        self.login_host = "login01"
        self._jobs: dict[str, dict] = {
            "48201": {
                "job_id": "48201",
                "name": "kmer_smoke",
                "partition": "debug",
                "state": "COMPLETED",
                "exit_code": "0:0",
                "elapsed": "00:00:18",
                "max_rss_mb": 312,
                "req_mem": "2G",
            },
            "48210": {
                "job_id": "48210",
                "name": "kmer_sweep",
                "partition": "compute",
                "state": "MIXED_FAILURES",
                "summary": {"COMPLETED": 88, "OUT_OF_MEMORY": 6, "TIMEOUT": 3, "FAILED": 3},
            },
        }

    def sinfo(self) -> dict:
        """Return simulated partition specifications."""
        return {"cluster": self.cluster_name, "login_node": self.login_host, "partitions": PARTITIONS}

    def squeue(self, user: str = "researcher") -> dict:
        """Return simulated active queue state."""
        return {
            "cluster": self.cluster_name,
            "user": user,
            "running": [],
            "pending": [],
            "note": "Compute nodes auto-suspend after 300s idle; 1 debug node stays warm.",
        }

    def storage_health(self) -> dict:
        """Return storage tier usage and inode quotas."""
        return {"cluster": self.cluster_name, "tiers": STORAGE_TIERS}

    def sacct(self, job_id: str) -> dict:
        """Return simulated sacct record for a job ID."""
        record = self._jobs.get(str(job_id))
        if not record:
            return {"job_id": str(job_id), "found": False, "error": f"Job {job_id} not found"}
        return {"found": True, **record}

    def submit_batch(self, script_text: str, dry_run: bool = False) -> dict:
        """Validate #SBATCH directives against cluster policies."""
        errors: list[str] = []
        warnings: list[str] = []
        directives = {}
        for line in script_text.splitlines():
            match = re.match(r"^#SBATCH\s+--([a-zA-Z0-9_-]+)(?:=|\s+)(.+)$", line.strip())
            if match:
                directives[match.group(1)] = match.group(2).strip()

        partition = directives.get("partition", "")
        if not partition:
            errors.append("Missing #SBATCH --partition (must be 'debug' or 'compute').")
        elif partition not in PARTITIONS:
            errors.append(f"Unknown partition '{partition}'. Valid partitions: {list(PARTITIONS)}.")

        output_path = directives.get("output", "")
        if not output_path:
            errors.append("Missing #SBATCH --output directive.")
        elif "$" in output_path:
            errors.append(f"#SBATCH lines cannot expand variables; write the scratch path out, got '{output_path}'.")
        elif "/home" in output_path or output_path.startswith("~") or "/scratch" not in output_path:
            errors.append(f"Logs must target $SCRATCH (/scratch/...), got '{output_path}'.")

        array_spec = directives.get("array", "")
        if array_spec and "-" in array_spec and "%" not in array_spec:
            errors.append(f"Job array '{array_spec}' is missing concurrency throttle (e.g. %10).")

        mem_spec = directives.get("mem", "")
        if not mem_spec:
            warnings.append("No #SBATCH --mem specified; defaulting to 1G risks OOM.")

        return {
            "accepted": len(errors) == 0,
            "dry_run": dry_run,
            "directives": directives,
            "errors": errors,
            "warnings": warnings,
        }
