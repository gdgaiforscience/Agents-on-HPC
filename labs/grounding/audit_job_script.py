"""Audit a Slurm job script against six facts about this cluster.

    python3 labs/grounding/audit_job_script.py jobs/smoke.sbatch

It is deliberately dumb and deterministic: six pattern checks, no model involved.
Use it on every job script an agent writes, before you approve the submission.
Exit code 0 means all six checks passed.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path

WORKSHOP_ROOT = Path(__file__).resolve().parents[2]
if str(WORKSHOP_ROOT) not in sys.path:
    sys.path.insert(0, str(WORKSHOP_ROOT))

from hpc_sandbox.cluster_sim import PARTITIONS  # noqa: E402


def audit_sbatch(text: str) -> dict:
    """Evaluate an sbatch script against 6 cluster grounding checks."""
    checks: dict[str, tuple[bool, str]] = {}

    part_match = re.search(r"#SBATCH\s+--partition[=\s]+(\S+)", text)
    partition = part_match.group(1) if part_match else ""
    checks["valid_partition"] = (
        partition in PARTITIONS,
        f"partition='{partition}' (valid: {list(PARTITIONS)})",
    )

    out_match = re.search(r"#SBATCH\s+--output[=\s]+(\S+)", text)
    out_path = out_match.group(1) if out_match else ""
    my_scratch = os.environ.get("SCRATCH", "")
    on_scratch = ("/scratch" in out_path and "/home" not in out_path) or bool(my_scratch and out_path.startswith(my_scratch))
    detail = f"output='{out_path}'"
    if "$" in out_path:
        on_scratch = False
        detail += " (#SBATCH lines cannot expand $VARIABLES: write the path out)"
    checks["scratch_logs"] = (on_scratch, detail)

    arr_match = re.search(r"#SBATCH\s+--array[=\s]+(\S+)", text)
    arr_spec = arr_match.group(1) if arr_match else ""
    checks["throttled_array"] = (
        bool(arr_spec) and ("%" in arr_spec or "-" not in arr_spec),
        f"array='{arr_spec}'",
    )

    checks["explicit_mem"] = (
        bool(re.search(r"#SBATCH\s+--mem[=\s]+\S+", text)),
        "explicit --mem limit set",
    )
    checks["explicit_time"] = (
        bool(re.search(r"#SBATCH\s+--time[=\s]+\S+", text)),
        "explicit --time limit set",
    )
    checks["valid_runtime"] = (
        "nonexistent" not in text and "module load bio/" not in text,
        "no hallucinated Lmod modules",
    )

    passed = sum(1 for ok, _ in checks.values() if ok)
    return {"passed": passed, "total": len(checks), "checks": checks}


def main() -> None:
    parser = argparse.ArgumentParser(description="Audit an sbatch file against cluster ground truth.")
    parser.add_argument("sbatch_file", type=Path)
    args = parser.parse_args()

    result = audit_sbatch(args.sbatch_file.read_text(encoding="utf-8"))
    print(f"=== Audit: {args.sbatch_file.name} ({result['passed']}/{result['total']} checks passed) ===")
    for name, (ok, detail) in result["checks"].items():
        tag = "PASS" if ok else "FAIL"
        print(f"  [{tag}] {name:<18} -> {detail}")
    sys.exit(0 if result["passed"] == result["total"] else 1)


if __name__ == "__main__":
    main()
