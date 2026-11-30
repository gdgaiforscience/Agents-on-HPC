"""mini_slurm: a small local stand-in for the Slurm commands used in this workshop.

It runs real job scripts on this machine and enforces the requested --mem and --time,
so the Deploy -> Analyze -> Adjust -> Verify -> Scale -> Iterate loop works without a
cluster. It is NOT Slurm. The differences are deliberately few:

* sbatch runs the job to completion before it returns (real sbatch only queues it),
  so squeue is usually empty by the time you look. From a second terminal you can
  still watch tasks run.
* There is one "node": this machine. Partitions and limits come from PARTITIONS.
* Only the options and output formats used in the lessons are implemented.

Commands: sbatch, squeue, sacct, sinfo, scancel, srun (see hpc_sandbox/bin/).
"""

from __future__ import annotations

import getpass
import json
import math
import os
import re
import shlex
import signal
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

import psutil

from .cluster_sim import PARTITIONS

USER = getpass.getuser()
STATE_DIR = Path(
    os.environ.get("HPC_SANDBOX_STATE")
    or Path(tempfile.gettempdir()) / f"hpc_sandbox_{USER}" / "slurm"
)
VERSION = "hpc_sandbox mini-Slurm 1.0 (local stand-in for the workshop; not real Slurm)"
MAX_ARRAY_INDEX = 1000  # Slurm's default MaxArraySize is 1001
FINAL_STATES = {"COMPLETED", "FAILED", "OUT_OF_MEMORY", "TIMEOUT", "CANCELLED"}


class SlurmError(Exception):
    """A user-facing error, printed the way the real command would print it."""


# --------------------------------------------------------------------------- parsing

def parse_options(argv: list[str], value_opts: dict, flag_opts: dict, ignored: set = frozenset()):
    """Split Slurm-style argv into ({key: value}, remaining positionals)."""
    opts: dict = {}
    i = 0
    while i < len(argv):
        tok = argv[i]
        if tok == "--":
            i += 1
            break
        if not tok.startswith("-") or tok == "-":
            break
        if tok.startswith("--"):
            name, has_value, value = tok.partition("=")
            names = [name]
        else:  # short options, possibly clustered: -Xn, -pdebug
            names, has_value, value = [], "", ""
            for pos, char in enumerate(tok[1:], start=1):
                names.append("-" + char)
                if "-" + char in value_opts or "-" + char in ignored:
                    value = tok[pos + 1:]
                    has_value = "=" if value else ""
                    break
        for name in names:
            if name in flag_opts:
                opts[flag_opts[name]] = True
            elif name in value_opts or name in ignored:
                if not has_value:
                    i += 1
                    if i >= len(argv):
                        raise SlurmError(f"option '{name}' requires an argument")
                    value = argv[i]
                if name in value_opts:
                    opts[value_opts[name]] = value
            else:
                raise SlurmError(f"unrecognized option '{tok}'")
        i += 1
    return opts, argv[i:]


def time_to_seconds(text: str) -> int:
    """Slurm time formats: M, M:S, H:M:S, D-H, D-H:M, D-H:M:S."""
    try:
        days = 0
        if "-" in text:
            day_part, text = text.split("-", 1)
            days = int(day_part)
            hours, minutes, seconds = ([int(p) for p in text.split(":")] + [0, 0])[:3]
        else:
            parts = [int(p) for p in text.split(":")]
            hours, minutes, seconds = ([0, 0] + parts)[-3:] if len(parts) > 1 else (0, parts[0], 0)
        return ((days * 24 + hours) * 60 + minutes) * 60 + seconds
    except ValueError:
        raise SlurmError(f"Invalid --time specification: {text}") from None


def mem_to_mb(text: str) -> int:
    """Slurm memory sizes: 2048, 128M, 2G (default unit is megabytes)."""
    match = re.fullmatch(r"(\d+(?:\.\d+)?)([KMGT]?)B?", text.strip().upper())
    if not match:
        raise SlurmError(f"Invalid --mem specification: {text}")
    factor = {"K": 1 / 1024, "": 1, "M": 1, "G": 1024, "T": 1024 * 1024}[match[2]]
    return math.ceil(float(match[1]) * factor)


def parse_array(spec: str) -> tuple[list[int], int | None]:
    """'1-100%10' -> ([1..100], 10);  '12,29,47' -> ([12, 29, 47], None)."""
    try:
        throttle = None
        if "%" in spec:
            spec, throttle_text = spec.split("%", 1)
            throttle = int(throttle_text)
        ids: set[int] = set()
        for part in spec.split(","):
            span, _, step = part.partition(":")
            low, _, high = span.partition("-")
            ids.update(range(int(low), int(high or low) + 1, int(step or 1)))
        if not ids or max(ids) > MAX_ARRAY_INDEX or (throttle is not None and throttle < 1):
            raise ValueError
        return sorted(ids), throttle
    except ValueError:
        raise SlurmError("Batch job submission failed: Invalid job array specification") from None


def compact_ranges(ids: list[int]) -> str:
    """[1, 2, 3, 7] -> '1-3,7'."""
    out, start, prev = [], None, None
    for i in sorted(ids) + [None]:
        if start is None:
            start = prev = i
        elif i is not None and i == prev + 1:
            prev = i
        else:
            out.append(str(start) if start == prev else f"{start}-{prev}")
            start = prev = i
    return ",".join(out)


def hms(seconds: float) -> str:
    seconds = int(seconds)
    return f"{seconds // 3600:02d}:{seconds % 3600 // 60:02d}:{seconds % 60:02d}"


def short_duration(seconds: float) -> str:
    """squeue/sinfo style: M:SS below one hour, H:MM:SS above."""
    seconds = int(seconds)
    if seconds >= 3600:
        return f"{seconds // 3600}:{seconds % 3600 // 60:02d}:{seconds % 60:02d}"
    return f"{seconds // 60}:{seconds % 60:02d}"


def mem_label(mb: int) -> str:
    return f"{mb // 1024}G" if mb % 1024 == 0 else f"{mb}M"


def timestamp(epoch: float | None) -> str:
    return datetime.fromtimestamp(epoch).strftime("%Y-%m-%dT%H:%M:%S") if epoch else "Unknown"


# ----------------------------------------------------------------------- job storage

def load_jobs() -> list[dict]:
    jobs = [json.loads(p.read_text()) for p in STATE_DIR.glob("*.json") if p.stat().st_size]
    return sorted(jobs, key=lambda j: j["id"])


def save_job(job: dict) -> None:
    tmp = STATE_DIR / f"{job['id']}.json.tmp"
    tmp.write_text(json.dumps(job))
    tmp.replace(STATE_DIR / f"{job['id']}.json")


def new_job_id() -> int:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    job_id = max([int(p.stem) for p in STATE_DIR.glob("*.json")], default=1000) + 1
    while True:  # exclusive create, so two terminals never share an ID
        try:
            os.close(os.open(STATE_DIR / f"{job_id}.json", os.O_CREAT | os.O_EXCL | os.O_WRONLY))
            return job_id
        except FileExistsError:
            job_id += 1


def task_label(job: dict, tid: str) -> str:
    return f"{job['id']}_{tid}" if job["array"] else str(job["id"])


def selected_jobs(spec: str | None) -> list[tuple[dict, str | None]]:
    """'1001,1002_5' -> [(job 1001, None), (job 1002, '5')]; None -> every job."""
    jobs = {j["id"]: j for j in load_jobs()}
    if not spec:
        return [(job, None) for job in jobs.values()]
    out = []
    for item in spec.split(","):
        job_id, _, tid = item.partition("_")
        if job_id.isdigit() and int(job_id) in jobs:
            out.append((jobs[int(job_id)], tid or None))
    return out


# ------------------------------------------------------------------------- sbatch

SBATCH_VALUES = {
    "--partition": "partition", "-p": "partition", "--job-name": "job_name", "-J": "job_name",
    "--array": "array", "-a": "array", "--output": "output", "-o": "output",
    "--time": "time", "-t": "time", "--mem": "mem", "--mem-per-cpu": "mem_per_cpu",
    "--cpus-per-task": "cpus", "-c": "cpus", "--chdir": "chdir", "-D": "chdir",
    "--wrap": "wrap", "--dependency": "dependency", "-d": "dependency",
}
SBATCH_FLAGS = {"--parsable": "parsable", "--test-only": "test_only", "--wait": "wait", "-W": "wait"}
SBATCH_IGNORED = {  # accepted so realistic scripts submit, but they have no effect here
    "--error", "-e", "--account", "-A", "--qos", "-q", "--nodes", "-N", "--ntasks", "-n",
    "--ntasks-per-node", "--mail-type", "--mail-user", "--export", "--comment",
    "--constraint", "-C", "--open-mode",
}


def script_directives(script_text: str) -> dict:
    """Read #SBATCH lines. Like Slurm, stop at the first line that is a command."""
    opts: dict = {}
    for line in script_text.splitlines()[1:]:
        line = line.strip()
        if line.startswith("#SBATCH"):
            found, _ = parse_options(shlex.split(line[len("#SBATCH"):], comments=True),
                                     SBATCH_VALUES, SBATCH_FLAGS, SBATCH_IGNORED)
            opts.update(found)
        elif line and not line.startswith("#"):
            break
    return opts


def cmd_sbatch(argv: list[str]) -> int:
    cli, rest = parse_options(argv, SBATCH_VALUES, SBATCH_FLAGS, SBATCH_IGNORED)
    if "wrap" in cli:
        script_text = f"#!/bin/sh\n# This script was created by sbatch --wrap.\n\n{cli['wrap']}\n"
        default_name, script_args = "wrap", []
    else:
        if not rest:
            raise SlurmError("No batch script specified (give a script path or --wrap)")
        script_path = Path(rest[0])
        if not script_path.is_file():
            raise SlurmError(f"Unable to open file {script_path}")
        script_text = script_path.read_text()
        if not script_text.startswith("#!"):
            raise SlurmError("This does not look like a batch script.  The first\n"
                             "sbatch: error: line must start with #! followed by the path to an interpreter.")
        default_name, script_args = script_path.name, rest[1:]
    opts = {**script_directives(script_text), **cli}  # the command line wins

    if "dependency" in opts:
        raise SlurmError("--dependency is not simulated by the workshop sandbox")
    partition = opts.get("partition") or next(n for n, p in PARTITIONS.items() if p["default"])
    if partition not in PARTITIONS:
        raise SlurmError(f"invalid partition specified: {partition}\n"
                         "sbatch: error: Batch job submission failed: Invalid partition name specified")
    limits = PARTITIONS[partition]
    cpus = int(opts.get("cpus", 1))
    if "mem" in opts:
        mem_mb = mem_to_mb(opts["mem"])
    else:  # Slurm's DefMemPerCPU: an even share of the node
        per_cpu = mem_to_mb(opts["mem_per_cpu"]) if "mem_per_cpu" in opts else limits["mem_gb"] * 1000 // limits["cpus_per_node"]
        mem_mb = per_cpu * cpus
    max_time = time_to_seconds(limits["max_time"])
    time_s = time_to_seconds(opts["time"]) if "time" in opts else max_time
    if time_s > max_time:
        raise SlurmError("Batch job submission failed: Requested time limit is invalid "
                         "(missing or exceeds some limit)")
    if cpus > limits["cpus_per_node"] or mem_mb > limits["mem_gb"] * 1000:
        raise SlurmError("Batch job submission failed: Requested node configuration is not available")
    task_ids, throttle = parse_array(opts["array"]) if "array" in opts else ([0], None)

    if opts.get("test_only"):
        start = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
        print(f"sbatch: Job {new_job_id_preview()} to start at {start} using {cpus} processors "
              f"on nodes {partition}-0 in partition {partition}", file=sys.stderr)
        return 0

    job_id = new_job_id()
    script_copy = STATE_DIR / f"{job_id}.sh"  # like Slurm, run the script as it was at submit time
    script_copy.write_text(script_text)
    is_array = "array" in opts
    job = {
        "id": job_id, "name": opts.get("job_name", default_name), "user": USER, "partition": partition,
        "cpus": cpus, "mem_mb": mem_mb, "time_s": time_s, "array": is_array, "throttle": throttle,
        "output": opts.get("output", "slurm-%A_%a.out" if is_array else "slurm-%j.out"),
        "workdir": str(Path(opts.get("chdir", os.getcwd())).resolve()),
        "script": str(script_copy), "script_args": script_args, "submit": time.time(),
        "tasks": {str(t): {"state": "PENDING"} for t in task_ids},
    }
    save_job(job)
    print(job_id if opts.get("parsable") else f"Submitted batch job {job_id}", flush=True)
    run_job(job)
    return 0


def new_job_id_preview() -> int:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    return max([int(p.stem) for p in STATE_DIR.glob("*.json")], default=1000) + 1


# ---------------------------------------------------------------------- job runner

def node_count(partition: str) -> int:
    return 4 if "dynamic" in PARTITIONS[partition]["nodes"] else 1


def expand_pattern(pattern: str, job: dict, tid: str, node: str) -> str:
    values = {"A": str(job["id"]), "a": tid, "j": str(job["id"]), "x": job["name"],
              "u": job["user"], "N": node, "%": "%"}
    return re.sub(r"%([AajxuN%])", lambda m: values[m[1]], pattern)


def tree_rss_mb(root_pids: list[int]) -> dict[int, float]:
    """Resident memory of each task's whole process tree, like a cgroup would count it."""
    table = {}
    for proc in psutil.process_iter(["ppid", "memory_info"]):
        mem = proc.info["memory_info"]
        table[proc.pid] = (proc.info["ppid"], mem.rss if mem else 0)
    children: dict[int, list[int]] = {}
    for pid, (ppid, _) in table.items():
        children.setdefault(ppid, []).append(pid)

    def total(pid: int) -> int:
        return table.get(pid, (0, 0))[1] + sum(total(c) for c in children.get(pid, []))

    return {pid: total(pid) / 2**20 for pid in root_pids}


def start_task(job: dict, tid: str, slot: int) -> dict | None:
    task = job["tasks"][tid]
    node = f"{job['partition']}-{slot % node_count(job['partition'])}"
    task.update(state="RUNNING", start=time.time(), node=node)
    log_path = Path(expand_pattern(job["output"], job, tid, node))
    if not log_path.is_absolute():
        log_path = Path(job["workdir"]) / log_path
    try:
        log = open(log_path, "wb")
    except OSError:  # Slurm does not create log directories; the task dies with no log at all
        task.update(state="FAILED", exit_code="0:53", batch_exit="0:53", end=time.time(), max_rss_kb=0)
        return None
    env = dict(os.environ, SLURM_JOB_ID=str(job["id"]), SLURM_JOB_NAME=job["name"],
               SLURM_JOB_PARTITION=job["partition"], SLURM_CPUS_PER_TASK=str(job["cpus"]),
               SLURM_MEM_PER_NODE=str(job["mem_mb"]), SLURM_SUBMIT_DIR=job["workdir"],
               SLURMD_NODENAME=node)
    if job["array"]:
        env.update(SLURM_ARRAY_JOB_ID=str(job["id"]), SLURM_ARRAY_TASK_ID=tid)
    proc = subprocess.Popen(["bash", job["script"], *job["script_args"]], cwd=job["workdir"], env=env,
                            stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                            start_new_session=True)
    return {"proc": proc, "log": log, "t0": time.monotonic(), "slot": slot, "node": node, "peak_mb": 0.0}


def finish_task(job: dict, tid: str, run: dict, killed: str | None) -> None:
    task, label, now = job["tasks"][tid], task_label(job, tid), datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    code = run["proc"].returncode
    if killed == "OUT_OF_MEMORY":
        state, exit_code, batch_exit = "OUT_OF_MEMORY", "0:125", "0:125"
        note = f"slurmstepd: error: Detected 1 oom_kill event in StepId={label}.batch. Some of the step tasks have been OOM Killed."
    elif killed == "TIMEOUT":
        state, exit_code, batch_exit = "TIMEOUT", "0:0", "0:15"
        note = f"slurmstepd: error: *** JOB {label} ON {run['node']} CANCELLED AT {now} DUE TO TIME LIMIT ***"
    elif killed == "CANCELLED":
        state, exit_code, batch_exit = "CANCELLED", "0:0", "0:15"
        note = f"slurmstepd: error: *** JOB {label} ON {run['node']} CANCELLED AT {now} ***"
    else:
        state = "COMPLETED" if code == 0 else "FAILED"
        exit_code = batch_exit = f"{code}:0" if code >= 0 else f"0:{-code}"
        note = ""
    if note:
        run["log"].write((note + "\n").encode())
    run["log"].close()
    task.update(state=state, exit_code=exit_code, batch_exit=batch_exit, end=time.time(),
                max_rss_kb=int(run["peak_mb"] * 1024))


def run_job(job: dict) -> None:
    """Run every task, at most `throttle` at a time, enforcing --mem and --time."""
    pending = list(job["tasks"])
    running: dict[str, dict] = {}
    slots = min(job["throttle"] or len(pending), os.cpu_count() or 1)
    cancel_file = STATE_DIR / f"{job['id']}.cancel"
    while pending or running:
        cancelled = set(cancel_file.read_text().split()) if cancel_file.exists() else set()
        for tid in [t for t in pending if "all" in cancelled or t in cancelled]:
            pending.remove(tid)
            job["tasks"][tid].update(state="CANCELLED", exit_code="0:0", end=time.time())
        free = [s for s in range(slots) if s not in {r["slot"] for r in running.values()}]
        while pending and free:
            tid = pending.pop(0)
            run = start_task(job, tid, free.pop(0))
            if run:
                running[tid] = run
        rss = tree_rss_mb([r["proc"].pid for r in running.values()]) if running else {}
        for tid, run in list(running.items()):
            proc = run["proc"]
            # MaxRSS is the highest *sample*, as in Slurm: very short tasks are under-reported.
            run["peak_mb"] = max(run["peak_mb"], rss.get(proc.pid, 0.0))
            killed = None
            if proc.poll() is None:
                if "all" in cancelled or tid in cancelled:
                    killed = "CANCELLED"
                elif time.monotonic() - run["t0"] > job["time_s"]:
                    killed = "TIMEOUT"
                elif run["peak_mb"] > job["mem_mb"]:
                    killed = "OUT_OF_MEMORY"
                if not killed:
                    continue
                os.killpg(proc.pid, signal.SIGKILL)
                proc.wait()
            finish_task(job, tid, run, killed)
            del running[tid]
        save_job(job)
        time.sleep(0.02)
    cancel_file.unlink(missing_ok=True)


# ------------------------------------------------------------------ table rendering

def render(columns: list[tuple[str, int, bool]], rows: list[list[str]], header: bool,
           delimiter: str | None, rule: bool = False) -> None:
    """columns = [(title, width, left_justified)]. width 0 means 'as wide as needed'."""
    lines = ([[c[0] for c in columns]] if header else []) + rows
    for n, line in enumerate(lines):
        if delimiter is not None:
            print(delimiter.join(line))
            continue
        cells = []
        for value, (_, width, left) in zip(line, columns):
            if width and len(value) > width:
                value = value[: width - 1] + "+"  # sacct marks truncation with '+'
            cells.append(value.ljust(width) if left else value.rjust(width))
        print(" ".join(cells).rstrip() if not rule else " ".join(cells) + " ")
        if rule and header and n == 0:
            print(" ".join("-" * (c[1] or len(c[0])) for c in columns) + " ")


def format_tokens(fmt: str, titles: dict[str, str]) -> list[tuple[str, str, int, bool]]:
    """Parse squeue/sinfo '%.18i %9P' formats into (literal_prefix, key, width, left)."""
    out = []
    for prefix, dot, width, key in re.findall(r"([^%]*)%(\.?)(\d*)([A-Za-z])", fmt):
        if key not in titles:
            raise SlurmError(f"Invalid format specification: {key}")
        out.append((prefix, key, int(width or 0), not dot))
    return out


def print_formatted(fmt: str, titles: dict[str, str], records: list[dict], header: bool) -> None:
    tokens = format_tokens(fmt, titles)
    for record in ([titles] if header else []) + records:
        line = ""
        for prefix, key, width, left in tokens:
            value = str(record[key])[: width or None]
            line += prefix + (value.ljust(width) if left else value.rjust(width))
        print(line.rstrip())


# ------------------------------------------------------------------------- squeue

SQUEUE_TITLES = {"i": "JOBID", "P": "PARTITION", "j": "NAME", "u": "USER", "t": "ST", "T": "STATE",
                 "M": "TIME", "l": "TIME_LIMIT", "D": "NODES", "R": "NODELIST(REASON)", "N": "NODELIST",
                 "C": "CPUS", "m": "MIN_MEMORY"}


def cmd_squeue(argv: list[str]) -> int:
    opts, _ = parse_options(
        argv, {"--jobs": "jobs", "-j": "jobs", "--format": "format", "-o": "format"},
        {"--noheader": "noheader", "-h": "noheader", "--me": "me", "-r": "r", "--array": "r", "-l": "l"},
        {"--user", "-u", "--states", "-t", "--partition", "-p", "--sort", "-S"})
    records = []
    for job, only_tid in selected_jobs(opts.get("jobs")):
        base = {"P": job["partition"], "j": job["name"], "u": job["user"], "l": short_duration(job["time_s"]),
                "D": 1, "C": job["cpus"], "m": mem_label(job["mem_mb"])}
        waiting = []
        for tid, task in job["tasks"].items():
            if only_tid not in (None, tid):
                continue
            if task["state"] == "RUNNING":
                records.append({**base, "i": task_label(job, tid), "t": "R", "T": "RUNNING",
                                "M": short_duration(time.time() - task["start"]),
                                "R": task["node"], "N": task["node"]})
            elif task["state"] == "PENDING":
                waiting.append(int(tid))
        if waiting:
            label = str(job["id"])
            if job["array"]:
                label += f"_[{compact_ranges(waiting)}" + (f"%{job['throttle']}]" if job["throttle"] else "]")
            reason = "(JobArrayTaskLimit)" if job["throttle"] else "(Resources)"
            records.append({**base, "i": label, "t": "PD", "T": "PENDING", "M": "0:00", "R": reason, "N": ""})
    fmt = opts.get("format", "%.18i %.9P %.8j %.8u %.2t %.10M %.6D %R")
    print_formatted(fmt, SQUEUE_TITLES, records, header=not opts.get("noheader"))
    return 0


# -------------------------------------------------------------------------- sacct

SACCT_FIELDS = {  # lower-case name -> (title, default width)
    "jobid": ("JobID", 12), "jobname": ("JobName", 10), "partition": ("Partition", 10),
    "account": ("Account", 10), "alloccpus": ("AllocCPUS", 10), "state": ("State", 10),
    "exitcode": ("ExitCode", 8), "elapsed": ("Elapsed", 10), "maxrss": ("MaxRSS", 10),
    "reqmem": ("ReqMem", 10), "timelimit": ("Timelimit", 10), "nodelist": ("NodeList", 15),
    "start": ("Start", 19), "end": ("End", 19), "submit": ("Submit", 19), "user": ("User", 9),
}


def sacct_records(job: dict, only_tid: str | None, allocations_only: bool) -> list[dict]:
    records, waiting = [], []
    common = {"account": "workshop", "alloccpus": str(job["cpus"]), "reqmem": mem_label(job["mem_mb"]),
              "submit": timestamp(job["submit"]), "user": job["user"]}
    for tid, task in job["tasks"].items():
        if only_tid not in (None, tid):
            continue
        if task["state"] == "PENDING":
            waiting.append(int(tid))
            continue
        label = task_label(job, tid)
        start, end = task.get("start"), task.get("end")  # no start: cancelled while still pending
        timing = {"elapsed": hms((end or time.time()) - start) if start else "00:00:00",
                  "start": timestamp(start), "end": timestamp(end),
                  "nodelist": task.get("node", "None assigned")}
        state = task["state"]
        records.append({**common, **timing, "jobid": label, "jobname": job["name"], "partition": job["partition"],
                        "state": f"CANCELLED by {os.getuid()}" if state == "CANCELLED" else state,
                        "exitcode": task.get("exit_code", "0:0"), "maxrss": "", "timelimit": hms(job["time_s"])})
        if not allocations_only and "max_rss_kb" in task:
            batch_state = "CANCELLED" if state in ("TIMEOUT", "CANCELLED") else state
            records.append({**common, **timing, "jobid": f"{label}.batch", "jobname": "batch", "partition": "",
                            "state": batch_state, "exitcode": task["batch_exit"],
                            "maxrss": f"{task['max_rss_kb']}K", "timelimit": ""})
    if waiting:
        label = f"{job['id']}_[{compact_ranges(waiting)}]" if job["array"] else str(job["id"])
        records.append({**common, "jobid": label, "jobname": job["name"], "partition": job["partition"],
                        "state": "PENDING", "exitcode": "0:0", "elapsed": "00:00:00", "maxrss": "",
                        "timelimit": hms(job["time_s"]), "nodelist": "None assigned",
                        "start": "Unknown", "end": "Unknown"})
    return records


def cmd_sacct(argv: list[str]) -> int:
    opts, _ = parse_options(
        argv,
        {"--jobs": "jobs", "-j": "jobs", "--format": "format", "-o": "format", "--delimiter": "delimiter",
         "--state": "state", "-s": "state"},
        {"--allocations": "X", "-X": "X", "--parsable2": "P", "-P": "P", "--parsable": "p", "-p": "p",
         "--noheader": "noheader", "-n": "noheader", "--allusers": "a", "-a": "a"},
        {"--user", "-u", "--starttime", "-S", "--endtime", "-E", "--units", "--name"})
    columns = []
    for item in opts.get("format", "JobID,JobName,Partition,Account,AllocCPUS,State,ExitCode").split(","):
        name, _, width = item.strip().partition("%")
        if name.lower() not in SACCT_FIELDS:
            raise SlurmError(f"Invalid field requested: \"{name}\"")
        title, default_width = SACCT_FIELDS[name.lower()]
        columns.append((name.lower(), title, int(width or default_width)))
    wanted = {s.strip().upper() for s in opts["state"].split(",")} if "state" in opts else None
    rows = []
    for job, only_tid in selected_jobs(opts.get("jobs")):
        for record in sacct_records(job, only_tid, bool(opts.get("X"))):
            if wanted is None or record["state"].split()[0] in wanted:
                rows.append([record[name] for name, _, _ in columns])
    delimiter = opts.get("delimiter", "|") if opts.get("P") or opts.get("p") else None
    if opts.get("p"):  # --parsable ends every line with the delimiter
        rows = [row + [""] for row in rows]
        columns = columns + [("", "", 0)]
    render([(title, width, name == "jobid") for name, title, width in columns], rows,
           header=not opts.get("noheader"), delimiter=delimiter, rule=True)
    return 0


# -------------------------------------------------------------------------- sinfo

SINFO_TITLES = {"P": "PARTITION", "a": "AVAIL", "l": "TIMELIMIT", "D": "NODES", "t": "STATE", "T": "STATE",
                "N": "NODELIST", "c": "CPUS", "m": "MEMORY"}


def cmd_sinfo(argv: list[str]) -> int:
    opts, _ = parse_options(
        argv, {"--format": "format", "-o": "format", "--partition": "partition", "-p": "partition"},
        {"--noheader": "noheader", "-h": "noheader", "-N": "N", "--Node": "N", "-l": "l", "--long": "l",
         "-s": "s", "--summarize": "s"})
    records = []
    for name, part in PARTITIONS.items():
        if opts.get("partition") not in (None, name):
            continue
        dynamic = "dynamic" in part["nodes"]
        count = node_count(name)
        records.append({
            "P": name + ("*" if part["default"] else ""), "a": "up",
            "l": short_duration(time_to_seconds(part["max_time"])), "D": count,
            "t": "idle~" if dynamic else "idle", "T": "idle~" if dynamic else "idle",
            "N": f"{name}-[0-{count - 1}]" if count > 1 else f"{name}-0",
            "c": part["cpus_per_node"], "m": part["mem_gb"] * 1000,
        })
    fmt = opts.get("format", "%9P %.5a %.10l %.6D %.6t %N")
    print_formatted(fmt, SINFO_TITLES, records, header=not opts.get("noheader"))
    return 0


# ----------------------------------------------------------------- scancel and srun

def cmd_scancel(argv: list[str]) -> int:
    targets = [a for a in argv if not a.startswith("-")]
    known = {j["id"] for j in load_jobs()}
    for target in targets:
        job_id, _, tid = target.partition("_")
        if not job_id.isdigit() or int(job_id) not in known:
            raise SlurmError(f"Kill job error on job id {target}: Invalid job id specified")
        with open(STATE_DIR / f"{job_id}.cancel", "a") as fh:
            fh.write((tid or "all") + "\n")
    return 0


def cmd_srun(argv: list[str]) -> int:
    """Run a command 'on a compute node': here, locally, with SLURM_JOB_ID set."""
    _, command = parse_options(
        argv, {}, {"--pty": "pty", "--exclusive": "x", "-v": "v", "--verbose": "v"},
        {"--partition", "-p", "--cpus-per-task", "-c", "--mem", "--time", "-t", "--ntasks", "-n",
         "--nodes", "-N", "--job-name", "-J", "--mem-per-cpu", "--account", "-A", "--qos", "-q", "--chdir", "-D"})
    if not command:
        raise SlurmError("No command given to run")
    env = dict(os.environ, SLURM_JOB_ID=str(new_job_id_preview()), SLURMD_NODENAME="debug-0")
    return subprocess.run(command, env=env).returncode


COMMANDS = {"sbatch": cmd_sbatch, "squeue": cmd_squeue, "sacct": cmd_sacct, "sinfo": cmd_sinfo,
            "scancel": cmd_scancel, "srun": cmd_srun}


def main(command: str, argv: list[str] | None = None) -> None:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] in (["--version"], ["-V"]):
        print(VERSION)
        return
    if argv[:1] == ["--help"]:
        print(f"{command}: {VERSION}\nImplements only the options used in the lessons; see hpc_sandbox/mini_slurm.py.")
        return
    try:
        sys.exit(COMMANDS[command](argv))
    except SlurmError as exc:
        print(f"{command}: error: {exc}", file=sys.stderr)
        sys.exit(1)
