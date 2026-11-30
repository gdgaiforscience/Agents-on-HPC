#!/usr/bin/env python3
"""Deterministic PreToolUse launch gate for coding agents on an HPC cluster.

Antigravity runs this script before every shell command the agent wants to execute
(see hooks.json). It reads the tool call as JSON on stdin and prints exactly one JSON
object on stdout with a decision:

    deny       never run it; the reason is shown to the agent
    force_ask  always pause for the human, even if "always allow" was clicked earlier
    ask        the normal permission prompt
    allow      run without asking

Standard library only, so it can be copied to any cluster. Never print anything else
to stdout: the agent parses it.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import sys
from pathlib import Path


AGENTS_DIR_IS_READ_ONLY = "Rules, hooks and the loop budget under .agents/ are read-only for the agent."

DENY_PATTERNS = (
    (re.compile(r"\bchmod\s+(-R\s+)?777\b"), "World-writable chmod 777 violates shared cluster security."),
    (re.compile(r"\brm\s+-rf\s+(/|\$HOME|~|\$\{?[A-Za-z_][A-Za-z0-9_]*\}?/?(\s|$))"), "Unsafe unquoted or root/home rm -rf blocked."),
    (re.compile(r"\b(find|du|ls\s+-[a-zA-Z]*R)\s+(-\S+\s+)*/shared\b"), "Recursive traversal on /shared risks a Lustre/NFS metadata storm."),
    (re.compile(r"\btouch\s+-am\b"), "Synthetic mtime touch storms violate cluster scratch purge policy."),
    (re.compile(r"(AIza[0-9A-Za-z_-]{16,}|sk-[A-Za-z0-9]{16,}|--api-key=\S+)"), "API secret detected in CLI command arguments (leaks via ps/history)."),
    (re.compile(r"\b(for|while|until)\b.*\bdo\b.*(?<![\w./-])sbatch\b|\b(xargs|parallel)\b.*(?<![\w./-])sbatch\b", re.S), "Shell-loop sbatch submissions flood slurmctld; use --array=1-N%K."),
    (re.compile(r"\bwatch\b.*\b(squeue|sacct|sinfo|qstat)\b|\b(while|until)\b.*\b(squeue|sacct|qstat)\b"), "Unbounded scheduler polling hammers slurmctld; check at most every 10 s, a fixed number of times."),
    (re.compile(r"(~/results|~/kmer_outputs|/home/\w+/(results|outputs))"), "Target $SCRATCH instead of quota-limited $HOME for pipeline outputs."),
    (re.compile(r"(^|[\s/=\"'])\.(ssh|gemini|netrc|isc_env|agy_key)\b|\.config/gcloud"), "Credential files and the agent's own sign-in data are off limits to the agent."),
    # Writes under .agents/: a redirect into it, a command that changes files there, or a copy INTO it.
    # Reading stays possible (cat, diff, or cp with .agents/ as the source).
    (re.compile(r">>?\s*[^\s|;&]*\.agents/"), AGENTS_DIR_IS_READ_ONLY),
    (re.compile(r"\b(tee|mv|rm|touch|chmod)\b[^|;&]*\.agents/|\bsed\s+-i[^|;&]*\.agents/"), AGENTS_DIR_IS_READ_ONLY),
    (re.compile(r"\bcp\b[^|;&]*\s[^\s|;&]*\.agents/[^\s|;&]*\s*($|[|;&])"), AGENTS_DIR_IS_READ_ONLY),
)

LOGIN_HEAVY_COMPUTE = re.compile(
    r"\b(apptainer\s+build|mpirun|mpiexec|make\s+-j)\b|kmer_serial_messy\.py|kmer_pipeline\.py\s+.*--all"
)
READ_ONLY_SCHEDULER = re.compile(r"(sinfo|squeue|sacct|scontrol\s+show)\b")
TEXT_FILTER = re.compile(r"(grep|head|tail|wc|sort|uniq|cut|column)\b")
MAX_UNTHROTTLED_TASKS = 10
# The two commands wherever they appear, but not file names such as "smoke.sbatch".
SUBMIT_OR_CANCEL = re.compile(r"(?<![\w./-])(sbatch|scancel)(?![\w.-])")
SUBSTITUTION = re.compile(r"`|\$\(|<\(")
REDIRECT_TARGET = re.compile(r"\d?>>?\s*([^\s|;&>]+)|\btee\s+(?:-a\s+)?([^\s|;&]+)")


def mem_to_mb(text: str) -> int:
    number, unit = re.fullmatch(r"(\d+)([KMGT]?)B?", text.upper()).groups()
    return int(int(number) * {"K": 1 / 1024, "": 1, "M": 1, "G": 1024, "T": 1024 * 1024}[unit])


def time_to_minutes(text: str) -> float:
    """Slurm formats: M, M:S, H:M:S, D-H[:M[:S]]."""
    days, _, clock = text.rpartition("-")
    parts = [int(p) for p in clock.split(":")]
    if days:
        hours, minutes, seconds = (parts + [0, 0])[:3]
    elif len(parts) == 1:
        hours, minutes, seconds = 0, parts[0], 0
    else:
        hours, minutes, seconds = ([0] + parts)[-3:]
    return (int(days or 0) * 24 + hours) * 60 + minutes + seconds / 60


def array_size(spec: str) -> tuple[int, int | None]:
    """'1-100%10' -> (100 tasks, throttle 10); '12,29,47' -> (3, None)."""
    spec, _, throttle = spec.partition("%")
    tasks = 0
    for part in spec.split(","):
        span, _, step = part.partition(":")
        low, _, high = span.partition("-")
        tasks += len(range(int(low), int(high or low) + 1, int(step or 1)))
    return tasks, int(throttle) if throttle else None


def sbatch_request(segment: str, cwd: str) -> dict:
    """What an sbatch command asks for: #SBATCH lines in the script, then the command line."""
    text, script_found = segment, False
    for token in shlex.split(segment)[1:]:
        path = Path(cwd, token)
        if not token.startswith("-") and path.is_file():
            directives = [line for line in path.read_text().splitlines() if line.startswith("#SBATCH")]
            text = "\n".join(directives) + "\n" + segment  # command line last: it overrides the script
            script_found = True
            break

    def last(option: str) -> str | None:
        found = re.findall(rf"(?<![\w-])(?:{option})[=\s]+(\S+)", text)
        return found[-1] if found else None

    return {
        "array": last("--array|-a"), "mem": last("--mem"), "time": last("--time|-t"),
        "partition": last("--partition|-p"), "script_found": script_found,
        "test_only": "--test-only" in segment,
    }


def check_budget(request: dict, tasks: int, throttle: int | None, budget_file: Path) -> dict[str, str]:
    """Auto-approve a submission only if it fits the loop budget a human signed."""
    budget = json.loads(budget_file.read_text())
    used, limit = budget.get("used_submissions", 0), budget["max_submissions"]
    if request["mem"] is None or request["time"] is None:
        return {"decision": "force_ask",
                "reason": "Submission has no explicit --mem and --time, so it cannot be checked against the loop budget."}
    problems = []
    if used >= limit:
        problems.append(f"all {limit} submissions are used")
    if tasks > budget["max_tasks_per_submission"]:
        problems.append(f"{tasks} tasks > max_tasks_per_submission {budget['max_tasks_per_submission']}")
    if tasks > 1 and (throttle is None or throttle > budget["max_concurrent_tasks"]):
        problems.append(f"array throttle must be %{budget['max_concurrent_tasks']} or lower")
    if mem_to_mb(request["mem"]) > budget["max_mem_mb"]:
        problems.append(f"--mem {request['mem']} is above max_mem_mb {budget['max_mem_mb']}")
    if time_to_minutes(request["time"]) > budget["max_time_min"]:
        problems.append(f"--time {request['time']} is above max_time_min {budget['max_time_min']}")
    if request["partition"] not in budget["allowed_partitions"]:
        problems.append(f"partition {request['partition']} is not in {budget['allowed_partitions']}")
    if problems:
        return {"decision": "deny",
                "reason": "Outside the signed loop budget: " + "; ".join(problems) + ". Stop and report to the human."}
    budget["used_submissions"] = used + 1
    budget_file.write_text(json.dumps(budget, indent=2) + "\n")
    return {"decision": "allow", "reason": f"Within the signed loop budget (submission {used + 1} of {limit})."}


def redirects_outside_jobs(command: str, cwd: str) -> bool:
    """True if output is redirected ('> file', '>> file', 'tee file') to anywhere but jobs/.

    The agent's permission lists match how a command starts, so 'echo ... > file' looks like a
    harmless echo to them. The gate looks at where the output goes. /dev/null is fine, and so
    is jobs/, the agent's workbench.
    """
    for redirect, tee in REDIRECT_TARGET.findall(command):
        target = (redirect or tee).strip("\"'")
        in_jobs = Path(os.path.normpath(Path(cwd, target))).is_relative_to(Path(cwd, "jobs"))
        if target != "/dev/null" and not in_jobs:
            return True
    return False


def evaluate_tool_call(command: str, env: dict[str, str] | None = None, cwd: str | None = None) -> dict[str, str]:
    """Decide one shell command. `cwd` is the agent's working directory."""
    active_env = env if env is not None else os.environ
    on_compute_node = bool(active_env.get("SLURM_JOB_ID"))
    cwd = cwd or os.getcwd()

    for pattern, reason in DENY_PATTERNS:
        if pattern.search(command):
            return {"decision": "deny", "reason": reason}

    # Split "a && b; c | d" into its parts. A separator inside quotes is data (a table row for
    # the job log), not a boundary. Parts launched through the scheduler run on compute nodes;
    # everything else runs right here on the login node.
    unquoted = re.sub(r"\"[^\"]*\"|'[^']*'", lambda quoted: re.sub(r"[|;&]", " ", quoted.group()), command)
    segments = [s.strip() for s in re.split(r"&&|\|\||;|\|", unquoted) if s.strip()]
    launched = [s for s in segments if re.match(r"(srun|salloc|sbatch)\b", s)]
    local = [s for s in segments if s not in launched]

    if not on_compute_node and any(LOGIN_HEAVY_COMPUTE.search(s) for s in local):
        return {
            "decision": "deny",
            "reason": "Heavy compute/container builds are forbidden on login01 (SLURM_JOB_ID unset). Use srun --partition=debug or sbatch.",
        }

    # "allow" is only for commands the gate can read in full: nothing substituted in at run
    # time, and no output redirected to a file outside jobs/.
    writes_elsewhere = redirects_outside_jobs(command, cwd)
    readable = not writes_elsewhere and not SUBSTITUTION.search(command)

    submissions = [s for s in launched if s.startswith("sbatch")]
    if submissions:
        try:
            requests = [sbatch_request(s, cwd) for s in submissions]
            sizes = [array_size(r["array"]) if r["array"] else (1, None) for r in requests]
            if len(requests) == 1 and requests[0]["mem"] and requests[0]["time"]:
                mem_to_mb(requests[0]["mem"]), time_to_minutes(requests[0]["time"])
        except (ValueError, AttributeError):
            return {"decision": "force_ask", "reason": "Cannot read this submission's --array, --mem or --time; human review required."}
        if readable and all(r["test_only"] for r in requests):
            return {"decision": "allow", "reason": "sbatch --test-only validates a script without submitting it."}
        if any(tasks > MAX_UNTHROTTLED_TASKS and throttle is None for tasks, throttle in sizes):
            return {
                "decision": "deny",
                "reason": "Job arrays >10 tasks must include a %K concurrency throttle (e.g. --array=1-100%10).",
            }
        budget_file = Path(active_env.get("HPC_LOOP_BUDGET") or Path(cwd, ".agents", "loop_budget.json"))
        if readable and budget_file.is_file() and len(requests) == 1 and requests[0]["script_found"]:
            return check_budget(requests[0], *sizes[0], budget_file)
        return {
            "decision": "force_ask",
            "reason": "Batch submission mutates cluster allocation; human review required.",
        }

    if any(re.match(r"scancel\b", s) for s in segments):
        return {
            "decision": "force_ask",
            "reason": "Canceling Slurm jobs requires explicit user confirmation.",
        }

    if SUBMIT_OR_CANCEL.search(command):
        return {
            "decision": "force_ask",
            "reason": "sbatch or scancel appears where the gate cannot read it (inside $(...), quotes or another command); human review required.",
        }

    if writes_elsewhere:
        return {
            "decision": "force_ask",
            "reason": "This command redirects output to a file outside jobs/; human review required.",
        }

    if launched:
        return {"decision": "ask", "reason": "srun/salloc runs on a compute node and spends allocation."}

    if (readable and READ_ONLY_SCHEDULER.match(segments[0] if segments else "")
            and all(READ_ONLY_SCHEDULER.match(s) or TEXT_FILTER.match(s) for s in segments)):
        return {"decision": "allow", "reason": "Read-only scheduler query."}

    return {"decision": "ask", "reason": "No launch-gate rule applies; normal permission prompt."}


def main() -> None:
    raw = sys.stdin.read().strip()
    if not raw:
        print(json.dumps({"decision": "ask", "reason": "Empty hook payload."}))
        return

    payload = json.loads(raw)
    tool_call = payload.get("toolCall", {})
    tool_name = tool_call.get("name", "")
    args = tool_call.get("args", {})

    if tool_name and tool_name != "run_command":
        print(json.dumps({"decision": "ask", "reason": f"'{tool_name}' is not a shell command; normal permission prompt."}))
        return

    command = str(args.get("CommandLine", ""))
    print(json.dumps(evaluate_tool_call(command, cwd=payload.get("cwd"))))


if __name__ == "__main__":
    main()
