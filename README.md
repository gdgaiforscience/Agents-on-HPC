# Agents on HPC: hand the job loop to a coding agent, and stay in control

**ISC 2027 full-day tutorial (Monday 7 June 2027, Hamburg)** · Presenters: **Nate & Daniel**

A hands-on workshop (378 minutes hands-on, 42 minutes of live demonstration) for researchers who have run a few Bash, Slurm or PBS job scripts and now need to run a hundred times more. No experience with AI agents is assumed. Every step has a command or a prompt to copy, the output to expect, a short "what just happened", and a checkpoint.

## What attendees learn

How to get a coding agent to run a standard batch workflow, and how to check every step with a small deterministic program:

| Stage | The agent | Episode |
|:--|:--|:--|
| **1 Deploy** | adapts a job script, validates it, submits one small baseline job | [4](sessions/04-deploy.qmd) |
| **2 Analyze** | waits politely, reads the scheduler record, the log and the output | [5](sessions/05-analyze.qmd) |
| **3 Adjust** | changes the request by a rule, from what was measured | [6](sessions/06-adjust-verify.qmd) |
| **4 Verify** | reruns and proves the result is unchanged | [6](sessions/06-adjust-verify.qmd) |
| **5 Scale** | proves one task of the array, then launches 100, ten at a time | [7](sessions/07-scale.qmd) |
| **6 Iterate** | sorts failures, retries what can succeed, quarantines what cannot, inside a signed budget | [8](sessions/08-iterate.qmd) |

Episodes 0 to 3 prepare for the loop (cluster, agent, guardrails, grounding). Episode 9 turns the day into a contract for the attendee's own cluster and tears everything down. Code optimization with **OpenEvolve** is a separate, optional [bonus module](bonus/index.qmd).

## Quick start

**Attendees** start at [Episode 0](sessions/00-setup.qmd). It has one tab for each way of getting a cluster: your own Google Cloud project, a pre-warmed seat, or a laptop.

**Try the whole loop on a laptop in five minutes**, with no cloud, no agent and no API key. The repository includes a small stand-in scheduler (`sbatch`, `squeue`, `sacct`, `sinfo`, `scancel`, `srun`) that runs real job scripts locally and enforces the memory and time they request. You need Linux, macOS or WSL with Python 3.10 or newer.

```bash
git clone https://github.com/gdgaiforscience/isc27-agents-on-hpc.git ~/agents-on-hpc
cd ~/agents-on-hpc
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

source scripts/workshop_env.sh       # every new terminal: folder, Python, scheduler, $SCRATCH
python3 scripts/verify_setup.py      # free check; must end with "All required checks passed!"
bash scripts/catch_up.sh iterate     # Episodes 4 to 8 with plain commands
```

The last command generates 100 samples, submits a baseline job, right-sizes it, scales to a 100-task array, retries the six tasks that run out of memory, quarantines the three broken inputs, and ends with:

```text
RESULT: COMPLETE (3 quarantined, not processed)
```

## For instructors and maintainers

- [Pacing, live demos and the rehearsal checklist](instructor-notes.qmd). **Read the checklist first:** this revision was tested on the stand-in scheduler only, not on a live Slurm cluster, Google Cloud or a live agent session.
- [Provisioning per-attendee Slurm clusters on Google Cloud](instructor-gcp-setup.qmd).

After editing anything, from the workshop folder:

```bash
source scripts/workshop_env.sh
python3 -m pytest tests/test_workshop.py -q  # lab code, stand-in scheduler, launch gate, docs
python3 scripts/check_docs.py                # links, fences, placeholders, minutes add up
python3 scripts/build_prompt_library.py      # regenerate prompts.qmd from the episodes
python3 scripts/generate_figures.py          # regenerate assets/figures
quarto render                                # build the website into _site/
```

## Repository layout

| Path | Contents |
|:--|:--|
| [`index.qmd`](index.qmd) | Overview, the loop, the schedule, how to read an episode |
| [`scenario.qmd`](scenario.qmd) | The starting point: your project folder, the routine by hand, where it should go, and the eleven things that lie between |
| [`sessions/`](sessions/00-setup.qmd) | Episodes 0 to 9: set up, meet your agent, fence it, ground it, then Deploy, Analyze, Adjust & Verify, Scale, Iterate, and contract & teardown |
| [`agent-on-your-cluster.qmd`](agent-on-your-cluster.qmd) | Finding, installing or providing an agent on a shared cluster, for users and for administrators |
| [`bonus/`](bonus/index.qmd) | Optional module: evolve the compute kernel with OpenEvolve, then harden the evaluator |
| [`prompts.qmd`](prompts.qmd) | Every agent prompt of the day on one page (generated from the episodes) |
| [`reference.qmd`](reference.qmd), [`troubleshooting.qmd`](troubleshooting.qmd) | Cheat sheet (including Slurm and PBS side by side) and troubleshooting by symptom |
| [`instructor-notes.qmd`](instructor-notes.qmd), [`instructor-gcp-setup.qmd`](instructor-gcp-setup.qmd) | Pacing, live demos, rehearsal checklist, cluster provisioning |
| [`labs/guardrails/`](labs/guardrails/AGENTS.md) | Site rules (`AGENTS.md`), permission lists, the launch gate (`hpc_guard_hook.py`) and its hook file |
| [`labs/grounding/`](labs/grounding/slurm_mcp_server.py) | Read-only Slurm MCP server, job-script auditor, the `slurm-job-array` skill |
| [`labs/pipeline/`](labs/pipeline/kmer_pipeline.py) | Dataset generator, the k-mer worker, Slurm and PBS job scripts, container definition, `check_results.py` |
| [`labs/triage/`](labs/triage/loop_budget.json) | The `hpc-job-loop` skill, the loop budget, and the same caps as a Google ADK tool guard |
| [`labs/contracts/`](labs/contracts/contract_template.yaml) | Contract template and its validator |
| [`labs/bonus/`](labs/bonus/openevolve/initial_program.py) | OpenEvolve program, evaluators and configurations; two cheating programs and a hardened evaluator |
| [`hpc_sandbox/`](hpc_sandbox/mini_slurm.py) | The stand-in scheduler and the incident detector used in Episode 2 |
| [`scripts/`](scripts/workshop_env.sh) | `workshop_env.sh`, `verify_setup.py`, `catch_up.sh`, and the maintenance scripts above |
| [`gcp/`](gcp/student-slurm-cluster.yaml) | Cluster Toolkit blueprints, image definition, provisioning and teardown scripts, fleet manager |
| [`tests/`](tests/test_workshop.py) | The test suite |

## License

All teaching materials, scripts and Cluster Toolkit blueprints are released under the **MIT License**.
