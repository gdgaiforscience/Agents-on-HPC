"""Bounded Google ADK Job-Triage Agent with deterministic before_tool_callback guard."""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

LAB6_DIR = Path(__file__).resolve().parent
if str(LAB6_DIR) not in sys.path:
    sys.path.insert(0, str(LAB6_DIR))

from triage_tools import (  # noqa: E402
    _load_telemetry,
    draft_resubmission_sbatch,
    fetch_sacct_summary,
    tail_failed_logs,
)

MAX_RETRIES = 1
MAX_MEM_GB = 32
MAX_TIME_MINUTES = 120
MAX_RESUBMIT_TASKS = 20
NON_RETRYABLE_EXIT_CODES = {"2:0"}


@dataclass
class SimpleToolRef:
    name: str


@dataclass
class SimpleToolContext:
    state: dict[str, Any] = field(default_factory=dict)


def triage_policy_guard(
    tool: Any,
    args: dict[str, Any],
    tool_context: Any,
) -> Optional[dict[str, Any]]:
    """Google ADK before_tool_callback enforcing hard HPC safety & budget caps.

    Exact ADK keyword parameter names: (tool, args, tool_context).
    Returns None to allow execution, or a dict to short-circuit and block.
    """
    tool_name = getattr(tool, "name", str(tool))
    if tool_name != "draft_resubmission_sbatch":
        return None

    retry_attempt = int(args.get("retry_attempt", 1))
    mem_gb = int(args.get("mem_gb", 2))
    time_minutes = int(args.get("time_minutes", 15))
    task_ids = [int(t) for t in args.get("task_ids", [])]
    job_id = str(args.get("job_id", "48210"))
    submit_immediately = bool(args.get("submit_immediately", False))

    if retry_attempt > MAX_RETRIES:
        return {
            "status": "BLOCKED_BY_POLICY",
            "rule": "MAX_RETRIES",
            "reason": f"retry_attempt={retry_attempt} exceeds max_retries={MAX_RETRIES}; prevents infinite retry loops.",
        }
    if mem_gb > MAX_MEM_GB:
        return {
            "status": "BLOCKED_BY_POLICY",
            "rule": "MAX_MEM_GB",
            "reason": f"mem_gb={mem_gb} exceeds cap {MAX_MEM_GB}G.",
        }
    if time_minutes > MAX_TIME_MINUTES:
        return {
            "status": "BLOCKED_BY_POLICY",
            "rule": "MAX_TIME_MINUTES",
            "reason": f"time_minutes={time_minutes} exceeds cap {MAX_TIME_MINUTES}m.",
        }
    if not task_ids or len(task_ids) > MAX_RESUBMIT_TASKS:
        return {
            "status": "BLOCKED_BY_POLICY",
            "rule": "MAX_RESUBMIT_TASKS",
            "reason": f"Requested {len(task_ids)} tasks; allowed range is 1..{MAX_RESUBMIT_TASKS}.",
        }

    telemetry = _load_telemetry(job_id)
    by_id = {t["task_id"]: t for t in telemetry["tasks"]}
    bad_inputs = [
        tid for tid in task_ids
        if tid in by_id and by_id[tid]["exit_code"] in NON_RETRYABLE_EXIT_CODES
    ]
    if bad_inputs:
        return {
            "status": "BLOCKED_BY_POLICY",
            "rule": "NON_RETRYABLE_INPUT_ERROR",
            "reason": f"Refusing to resubmit ExitCode 2:0 (INPUT_ERROR) tasks {bad_inputs}; fix input FASTQ files first.",
        }

    state = getattr(tool_context, "state", {}) if tool_context else {}
    if submit_immediately and not state.get("human_approved", False):
        return {
            "status": "WAITING_HUMAN_CONFIRMATION",
            "rule": "HITL_APPROVAL_GATE",
            "reason": "Direct submission blocked until tool_context.state['human_approved'] is True.",
        }

    return None


def build_adk_triage_pipeline():
    """Construct the Google ADK SequentialAgent pipeline when google-adk is installed."""
    try:
        from google.adk.agents import LlmAgent, SequentialAgent
    except ImportError:
        return None

    diagnostic_agent = LlmAgent(
        name="SacctDiagnosticAgent",
        model="gemini-2.5-flash",
        instruction=(
            "Inspect Slurm array failures using fetch_sacct_summary and tail_failed_logs. "
            "Separate retryable resource errors (OOM, TIMEOUT) from non-retryable INPUT_ERROR (ExitCode 2:0)."
        ),
        tools=[fetch_sacct_summary, tail_failed_logs],
    )

    planner_agent = LlmAgent(
        name="BoundedResubmitPlanner",
        model="gemini-2.5-flash",
        instruction=(
            "Draft targeted, right-sized sbatch resubmission scripts ONLY for OOM and TIMEOUT tasks. "
            "Never include INPUT_ERROR tasks and never exceed 32 GB RAM or 1 retry."
        ),
        tools=[draft_resubmission_sbatch],
        before_tool_callback=triage_policy_guard,
    )

    return SequentialAgent(
        name="HpcJobTriagePipeline",
        sub_agents=[diagnostic_agent, planner_agent],
    )


def run_offline_verification() -> dict:
    """Exercise the diagnostic tools and before_tool_callback policy guard deterministically."""
    summary = fetch_sacct_summary("48210")
    logs = tail_failed_logs("48210", [12, 19, 17], max_lines=10)

    ctx = SimpleToolContext(state={"human_approved": False})
    tool_ref = SimpleToolRef(name="draft_resubmission_sbatch")

    oom_args = {"job_id": "48210", "task_ids": [12, 29, 47, 63, 78, 94], "mem_gb": 6, "time_minutes": 15, "retry_attempt": 1}
    oom_guard = triage_policy_guard(tool=tool_ref, args=oom_args, tool_context=ctx)
    oom_draft = draft_resubmission_sbatch(**oom_args) if oom_guard is None else oom_guard

    adversarial_retry = triage_policy_guard(
        tool=tool_ref,
        args={"job_id": "48210", "task_ids": [12, 17, 42], "mem_gb": 256, "time_minutes": 60, "retry_attempt": 5},
        tool_context=ctx,
    )
    input_error_retry = triage_policy_guard(
        tool=tool_ref,
        args={"job_id": "48210", "task_ids": [17, 42, 88], "mem_gb": 8, "time_minutes": 15, "retry_attempt": 1},
        tool_context=ctx,
    )

    return {
        "summary_counts": summary["counts"],
        "sample_logs_inspected": list(logs["logs"].keys()),
        "valid_oom_draft_status": oom_draft["status"],
        "adversarial_runaway_blocked": adversarial_retry,
        "input_error_retry_blocked": input_error_retry,
    }


if __name__ == "__main__":
    print(json.dumps(run_offline_verification(), indent=2))
