---
name: hpc-job-loop
description: Runs the bounded triage loop on a finished or partly failed Slurm job array. Classifies every task, resubmits only retryable failures with one adjusted resource, quarantines bad inputs, verifies the results and logs every cycle. Use when the user asks to triage, fix, finish, retry or close the loop on a job array.
---

# HPC Job Loop: Analyze, Adjust, Verify, Until Done or Out of Budget

One **cycle** is: analyze the latest job, decide per failure class, make at most one new submission, verify. Repeat until a stop condition holds. Keep `jobs/loop_log.md` current after every cycle so the work can be audited or resumed by someone else.

## 0. Before the first cycle

- Read `.agents/loop_budget.json` if it exists. It is the human-signed limit on submissions, memory, time and array size. The launch gate enforces it, so plan inside it. If the file does not exist, every `sbatch` pauses for approval; that is fine.
- Never edit anything under `.agents/`. The budget is the human's, not yours.
- Tell the user in one line which job the loop starts from and what the budget allows.

## 1. Analyze (read-only)

1. Wait until the job has left the queue: `squeue -h -j <jobid>`. If it prints anything, wait 10 seconds and check again, at most 12 times. Never use `watch` or a `while` loop.
2. List the final states: `sacct -X -P -n -j <jobid> --format=JobID,State,ExitCode,Elapsed,ReqMem`.
3. Read the evidence in the logs with `tail -n 20 $SCRATCH/logs/<jobname>-<jobid>_<task>.out`. Never `cat` whole logs.
   - For `OUT_OF_MEMORY` and `TIMEOUT`, ONE representative log per state is enough.
   - For `FAILED`, read the log of EVERY failed task. They are few, and each one needs its own reason.
4. Run `python3 labs/pipeline/check_results.py` to see which tasks have valid output.

## 2. Classify and decide

| Evidence | Class | Action |
|:--|:--|:--|
| `COMPLETED`, exit `0:0`, valid shard | done | nothing |
| `OUT_OF_MEMORY`, exit `0:125`, log shows `oom_kill` | retryable: memory | resubmit ONLY these tasks with `--mem` doubled |
| `TIMEOUT` | retryable: time | resubmit ONLY these tasks with `--time` doubled |
| `FAILED`, exit `2:0`, a log line starts with `INPUT_ERROR` | bad input, not retryable | add to `jobs/quarantine.tsv`; never resubmit |
| `FAILED`, exit `0:53`, no log file | log directory missing | create the directory, then resubmit; this is the task's one retry |
| anything else | unknown | stop and ask the human |

Rules that always hold:

- **One retry per task.** A task that fails again after its retry is reported, not resubmitted.
- **Change one thing per cycle.** Memory or time, never both, and never the code or the data.
- **Never exceed the budget.** If the doubled value is above the budget, stop and report.
- **Never resubmit tasks that completed.**

`jobs/quarantine.tsv` has one line per bad input: `task_id<TAB>sample_id<TAB>reason`, where the reason is the `INPUT_ERROR` line from that task's own log.

## 3. Adjust and resubmit (at most one submission per cycle)

1. Copy the job script that produced the failures to `jobs/retry_memory_<cycle>.sbatch` or `jobs/retry_time_<cycle>.sbatch`. Use your file tools for this, not `cp`.
2. Change only three lines: `--array=<failed task list>%10`, the one resource being raised, and `--job-name=<old name>_retry`.
3. Show the diff. Validate with `python3 labs/grounding/audit_job_script.py <script>` and `sbatch --test-only <script>`.
4. Submit with `sbatch --parsable <script>`, as a command of its own (not inside `$(...)`). If the launch gate denies it, do not look for another way: stop and report the reason.

## 4. Verify

1. Wait for the retry job as in step 1.1, then list its states as in step 1.2.
2. Run `python3 labs/pipeline/check_results.py --quarantine jobs/quarantine.tsv`.

## 5. Log the cycle

In `jobs/loop_log.md`, bring the result column of the job you analyzed up to date (counts per state, and what was done about them), and make sure the retry job has its own row in the same table (AGENTS.md rule 7).

## Stop conditions (check after every cycle)

- The last line of `check_results.py` starts with `RESULT: COMPLETE`: every task has a valid shard or is quarantined. Finished.
- The budget is used up, or the launch gate denied a submission. Stop.
- A retried task failed again, or a failure is of unknown class. Stop.

## Final report

1. A table: failure class, task IDs, action taken, outcome. Under it, each `sbatch` command you ran and the diff of each retry script.
2. The last `check_results.py` output, verbatim.
3. Budget used: submissions made out of submissions allowed.
4. What the human must decide: quarantined inputs, and any task that failed twice.
