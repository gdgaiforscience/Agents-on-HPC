#!/usr/bin/env bash
# Catch up: run, with plain commands, what your agent does in Episodes 4 to 8.
# Use it if you fell behind, joined after lunch, or want a clean reference run.
#
#   bash scripts/catch_up.sh kit        Episodes 2-3: install rules, launch gate, skill
#   bash scripts/catch_up.sh deploy     + Episodes 4-5: dataset and baseline smoke job
#   bash scripts/catch_up.sh adjust     + Episode 6: right-sized request, verified
#   bash scripts/catch_up.sh scale      + Episode 7: the throttled 100-task array
#   bash scripts/catch_up.sh iterate    + Episode 8: one bounded retry and quarantine
#
# Each stage first runs the stages before it. Nothing here needs an agent or an API key.
# Every job is written to jobs/loop_log.md, the job log your agent reads, so you can
# continue with the agent prompts of the next episode afterwards.

cd "$(dirname "${BASH_SOURCE[0]}")/.."
source scripts/workshop_env.sh   # before strict mode: conda's activate script is not 'set -u' clean
set -euo pipefail
STAGE="${1:-}"

say() { printf '\n=== %s ===\n' "$*"; }

wait_for() {  # wait_for <jobid>: bounded polling, 10 s apart, as AGENTS.md rule 5 asks
  for _ in $(seq 1 60); do
    [ -z "$(squeue -h -j "$1" 2>/dev/null)" ] && return 0
    sleep 10
  done
  echo "Job $1 is still queued or running after 10 minutes. Check: squeue -j $1" >&2
  exit 1
}

log_job() {  # log_job <job ID> <script> <purpose>: one row in the job log (AGENTS.md rule 7)
  local result
  result=$(sacct -X -P -n -j "$1" --format=State,ExitCode | sort | uniq -c | sed -e 's/^ *//' -e 's/|/ /' | paste -sd, - | sed 's/,/, /g')
  [ -f jobs/loop_log.md ] || printf '| time (UTC) | job ID | script | what it is for / what changed | result |\n|---|---|---|---|---|\n' > jobs/loop_log.md
  printf '| %s | %s | %s | %s (catch-up script) | %s |\n' "$(date -u '+%Y-%m-%d %H:%M')" "$1" "$2" "$3" "$result" >> jobs/loop_log.md
}

stage_kit() {
  say "Agent kit: rules, launch gate and job-array skill (existing files are kept)"
  mkdir -p .agents/skills jobs
  cp -n labs/guardrails/AGENTS.md AGENTS.md
  cp -n labs/guardrails/hooks.json .agents/hooks.json
  cp -rn labs/grounding/skills/slurm-job-array .agents/skills/
  [ -f agent_settings.json ] || sed "s#WORKSHOP_ROOT#$WORKSHOP_ROOT#" labs/guardrails/settings.json > agent_settings.json
  ls AGENTS.md agent_settings.json .agents/hooks.json .agents/skills/slurm-job-array/SKILL.md
}

stage_deploy() {
  say "Episode 4: dataset (generated on the debug node, not the login node)"
  if [ ! -f "$SCRATCH/fastq_data/manifest.tsv" ]; then
    srun --partition=debug python3 labs/pipeline/generate_fastq_dataset.py --output-dir "$SCRATCH/fastq_data"
  fi
  say "Episode 4: baseline smoke job"
  mkdir -p jobs "$SCRATCH/logs"
  sed "s#/scratch/%u#$SCRATCH#" labs/pipeline/submit_smoke.sbatch > jobs/smoke.sbatch
  python3 labs/grounding/audit_job_script.py jobs/smoke.sbatch
  SMOKE_JOB=$(sbatch --parsable jobs/smoke.sbatch)
  echo "Submitted smoke job $SMOKE_JOB"
  say "Episode 5: analyze"
  wait_for "$SMOKE_JOB"
  sacct -X -j "$SMOKE_JOB" --format=JobID,JobName,State,ExitCode,Elapsed,ReqMem,Timelimit
  tail -n 5 "$SCRATCH/logs/kmer_smoke-${SMOKE_JOB}_1.out"
  python3 labs/pipeline/check_results.py --tasks 1
  log_job "$SMOKE_JOB" jobs/smoke.sbatch "Baseline smoke test: one task on debug"
}

stage_adjust() {
  say "Episode 6: keep the baseline, right-size the request, verify the science is unchanged"
  mkdir -p "$SCRATCH/baseline"
  cp "$SCRATCH/kmer_shards/shard_0001.json" "$SCRATCH/baseline/shard_0001.json"
  cp jobs/smoke.sbatch jobs/smoke.baseline.sbatch
  sed -i.bak -e 's/--mem=2G/--mem=128M/' -e 's/--time=00:15:00/--time=00:02:00/' jobs/smoke.sbatch
  rm jobs/smoke.sbatch.bak
  diff jobs/smoke.baseline.sbatch jobs/smoke.sbatch || true
  VERIFY_JOB=$(sbatch --parsable jobs/smoke.sbatch)
  wait_for "$VERIFY_JOB"
  sacct -X -j "$VERIFY_JOB" --format=JobID,JobName,State,ExitCode,Elapsed,ReqMem,Timelimit
  python3 labs/pipeline/check_results.py --compare "$SCRATCH/baseline/shard_0001.json" "$SCRATCH/kmer_shards/shard_0001.json"
  log_job "$VERIFY_JOB" jobs/smoke.sbatch "Right-sized rerun: --mem 2G -> 128M, --time 00:15:00 -> 00:02:00; science identical"
}

stage_scale() {
  say "Episode 7: array script with the verified request, one task first, then all 100"
  # On the workshop cluster, Episode 7 also builds $SCRATCH/kmer.sif; the script uses it if present.
  sed -e "s#/scratch/%u#$SCRATCH#" -e 's/--mem=2G/--mem=128M/' -e 's/--time=00:15:00/--time=00:02:00/' \
    labs/pipeline/submit_array.sbatch > jobs/array.sbatch
  python3 labs/grounding/audit_job_script.py jobs/array.sbatch
  ONE_TASK_JOB=$(sbatch --parsable --array=1 --partition=debug jobs/array.sbatch)
  wait_for "$ONE_TASK_JOB"
  python3 labs/pipeline/check_results.py --compare "$SCRATCH/baseline/shard_0001.json" "$SCRATCH/kmer_shards/shard_0001.json"
  log_job "$ONE_TASK_JOB" jobs/array.sbatch "One-task test of the array script on debug; science identical"
  ARRAY_JOB=$(sbatch --parsable jobs/array.sbatch)
  echo "$ARRAY_JOB" > jobs/array_job_id.txt
  echo "Submitted array job $ARRAY_JOB"
  wait_for "$ARRAY_JOB"
  sacct -X -P -n -j "$ARRAY_JOB" --format=State,ExitCode | sort | uniq -c
  log_job "$ARRAY_JOB" jobs/array.sbatch "Full array: 100 tasks, at most 10 at once"
}

stage_iterate() {
  say "Episode 8: classify failures, retry memory failures once at double --mem, quarantine bad inputs"
  ARRAY_JOB=$(cat jobs/array_job_id.txt)
  OOM=$(sacct -X -P -n -j "$ARRAY_JOB" --format=JobID,State | grep OUT_OF_MEMORY | cut -d'|' -f1 | cut -d_ -f2 | paste -sd, - || true)
  BAD=$(sacct -X -P -n -j "$ARRAY_JOB" --format=JobID,State,ExitCode | grep 'FAILED|2:0' | cut -d'|' -f1 | cut -d_ -f2 || true)
  printf 'task_id\tsample_id\treason\n' > jobs/quarantine.tsv
  for task in $BAD; do
    printf '%s\tsample_%03d\t%s\n' "$task" "$task" "$(tail -n 1 "$SCRATCH/logs/kmer_sweep-${ARRAY_JOB}_${task}.out")" >> jobs/quarantine.tsv
  done
  cat jobs/quarantine.tsv
  if [ -n "$OOM" ]; then
    sed -e "s/--array=1-100%10/--array=${OOM}%10/" -e 's/--mem=128M/--mem=256M/' \
      -e 's/--job-name=kmer_sweep/--job-name=kmer_sweep_retry/' jobs/array.sbatch > jobs/retry_memory_1.sbatch
    diff jobs/array.sbatch jobs/retry_memory_1.sbatch || true
    RETRY_JOB=$(sbatch --parsable jobs/retry_memory_1.sbatch)
    echo "Submitted retry job $RETRY_JOB for tasks $OOM"
    wait_for "$RETRY_JOB"
    sacct -X -P -n -j "$RETRY_JOB" --format=JobID,State,ExitCode,ReqMem
    log_job "$RETRY_JOB" jobs/retry_memory_1.sbatch "Retry of tasks $OOM with --mem 128M -> 256M"
  fi
  python3 labs/pipeline/check_results.py --quarantine jobs/quarantine.tsv
}

case "$STAGE" in
  kit)     stage_kit ;;
  deploy)  stage_kit; stage_deploy ;;
  adjust)  stage_kit; stage_deploy; stage_adjust ;;
  scale)   stage_kit; stage_deploy; stage_adjust; stage_scale ;;
  iterate) stage_kit; stage_deploy; stage_adjust; stage_scale; stage_iterate ;;
  *) sed -n '2,12p' "$0"; exit 1 ;;
esac
say "Catch-up stage '$STAGE' finished"
