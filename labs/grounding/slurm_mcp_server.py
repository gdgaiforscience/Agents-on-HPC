"""Read-only Slurm MCP server: gives an agent facts about this cluster instead of guesses.

It exposes ONLY inspection tools. There is no submit, cancel or modify tool, so
looking at the cluster can never change it. Submissions stay shell commands, where the
launch gate (labs/guardrails) and the human can review them.

When the Slurm commands are on PATH (a real cluster, or the workshop sandbox stand-in)
the tools run them. Otherwise they return the built-in example cluster, so the server
can be explored on any laptop.
"""

from __future__ import annotations

import argparse
import copy
import getpass
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from mcp.server.fastmcp import FastMCP

WORKSHOP_ROOT = Path(__file__).resolve().parents[2]
if str(WORKSHOP_ROOT) not in sys.path:
    sys.path.insert(0, str(WORKSHOP_ROOT))

from hpc_sandbox import MockSlurmCluster  # noqa: E402

mcp = FastMCP("slurm-readonly")
_EXAMPLE = MockSlurmCluster()


def _query(command: list[str], columns: list[str]) -> list[dict]:
    """Run a read-only scheduler command that prints '|'-separated rows."""
    out = subprocess.check_output(command, text=True, timeout=10)
    return [dict(zip(columns, line.split("|"))) for line in out.strip().splitlines() if line]


@mcp.tool()
def get_partitions() -> dict:
    """Return the partitions that exist on this cluster, with node counts, CPUs, memory and max wall-time."""
    if shutil.which("sinfo"):
        rows = _query(["sinfo", "-o", "%P|%a|%l|%D|%c|%m", "--noheader"],
                      ["partition", "avail", "max_time", "nodes", "cpus_per_node", "memory_mb_per_node"])
        return {"source": "sinfo", "note": "'*' marks the default partition", "partitions": rows}
    return {"source": "built-in example cluster (no sinfo on PATH)", **_EXAMPLE.sinfo()}


@mcp.tool()
def get_queue_status(user: str = "") -> dict:
    """Return the running and pending jobs of a user (default: the current user)."""
    user = user or getpass.getuser()
    if shutil.which("squeue"):
        rows = _query(["squeue", "-u", user, "-o", "%i|%j|%P|%T|%M|%l", "--noheader"],
                      ["job_id", "name", "partition", "state", "time_used", "time_limit"])
        return {"source": "squeue", "user": user, "jobs": rows}
    return {"source": "built-in example cluster (no squeue on PATH)", **_EXAMPLE.squeue(user=user)}


@mcp.tool()
def get_storage_health() -> dict:
    """Return where $HOME and $SCRATCH are, the site storage policy for each, and free scratch space."""
    tiers = copy.deepcopy(_EXAMPLE.storage_health()["tiers"])
    for tier in tiers.values():  # keep the policy; drop the example cluster's made-up usage numbers
        for key in ("used_mb", "used_gb", "inodes_used"):
            tier.pop(key, None)
    tiers["home"]["path"] = str(Path.home())
    scratch = os.environ.get("SCRATCH")
    if scratch:
        tiers["scratch"]["path"] = scratch
        if Path(scratch).is_dir():
            tiers["scratch"]["free_gb"] = round(shutil.disk_usage(scratch).free / 2**30, 1)
    return {"source": "site policy + this session's environment", "tiers": tiers}


@mcp.tool()
def get_job_accounting(job_id: str) -> dict:
    """Return the final state, exit code, elapsed time and memory of every task and step of a job."""
    if shutil.which("sacct"):
        rows = _query(["sacct", "-j", str(job_id), "--format=JobID,State,ExitCode,Elapsed,MaxRSS,ReqMem",
                       "--parsable2", "--noheader"],
                      ["job_id", "state", "exit_code", "elapsed", "max_rss", "req_mem"])
        return {"source": "sacct", "job_id": str(job_id),
                "note": "max_rss is sampled and only reported on .batch steps", "rows": rows}
    return {"source": "built-in example cluster (no sacct on PATH)", **_EXAMPLE.sacct(str(job_id))}


def run_self_test() -> dict:
    """Call all four read-only tools once."""
    tools = list(mcp._tool_manager._tools.keys()) if hasattr(mcp, "_tool_manager") else [
        "get_partitions",
        "get_queue_status",
        "get_storage_health",
        "get_job_accounting",
    ]
    return {
        "server": "slurm-readonly",
        "registered_tools": tools,
        "partitions": get_partitions(),
        "queue": get_queue_status(),
        "storage": get_storage_health(),
        "accounting_sample": get_job_accounting("48201"),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Read-only Slurm MCP Server")
    parser.add_argument("--self-test", action="store_true", help="Print JSON output of all 4 read-only tools and exit")
    args = parser.parse_args()

    if args.self_test:
        print(json.dumps(run_self_test(), indent=2))
    else:
        mcp.run()


if __name__ == "__main__":
    main()
