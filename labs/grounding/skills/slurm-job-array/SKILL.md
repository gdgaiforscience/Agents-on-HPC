---
name: slurm-job-array
description: Writes, validates and submits Slurm job scripts for this cluster, from a one-task smoke test to a throttled job array. Use whenever the user asks to write, submit, run, scale or resubmit a batch job or a sweep over many input files.
---

# Site HPC Skill: Smoke Test First, Then a Throttled Job Array

Follow these steps in order whenever you write or change a job script.

## 1. Read the cluster before you write anything

- Run `echo "$SCRATCH $WORKSHOP_ROOT"`. If either is empty, stop: tell the user to run `source scripts/workshop_env.sh` and restart you. Job scripts need both.
- Call `get_partitions` (slurm-readonly MCP), or run `sinfo -o "%P|%a|%l|%D|%c|%m"`. Use only partition names you saw. On this cluster `debug` is for one-task tests and `compute` is for arrays.
- The scratch path for `--output` lines is the value of `$SCRATCH` (also reported by `get_storage_health`).

## 2. Write the script under `jobs/` with explicit, literal settings

- Always set `--job-name`, `--partition`, `--cpus-per-task`, `--mem`, `--time` and `--output`.
- `--output` must be `<absolute scratch path>/logs/%x-%A_%a.out`. `#SBATCH` lines cannot expand `$SCRATCH` or `$USER`, so write the path out. Create `<scratch>/logs` before submitting: Slurm will not, and the task then dies without a log.
- Inside the script body, use `$SCRATCH` and `$WORKSHOP_ROOT` for data and code paths.
- A one-task test uses `--array=1` on `debug`. A sweep uses `--array=<first>-<last>%10` on `compute`. Never more than 10 concurrent tasks, and never an `sbatch` loop.
- When you edit an existing script, change only what was asked and show the diff. Create and edit files under `jobs/` with your file tools, not with `cp` or `sed -i`.

## 3. Validate before you submit

- `python3 labs/grounding/audit_job_script.py jobs/<script>` must print `6/6 checks passed`.
- `sbatch --test-only jobs/<script>` must print one line starting with `sbatch: Job` and no line containing `error`. Nothing is submitted by this command; the job ID it shows is only a preview.

## 4. Submit once, and say what you did

- `sbatch --parsable jobs/<script>` prints only the job ID. Run it as a command of its own, not inside `$(...)` or a variable assignment: the launch gate has to be able to read it.
- Report the job ID, the script path and the exact command, and add the job's row to `jobs/loop_log.md` (AGENTS.md rule 7). Do not wait for the job unless asked.

## 5. Scale only what one task has proven

- Never submit an array until a one-task run of the same script body has finished `COMPLETED` with exit code `0:0` and its output has been checked: `python3 labs/pipeline/check_results.py --tasks <task>`, or `--compare` against a kept baseline.
- To run one task of an array script as a test, override on the command line: `sbatch --array=1 --partition=debug jobs/<script>`. Command-line options win over `#SBATCH` lines.
