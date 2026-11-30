# Agents on HPC: hand the job loop to a coding agent, and stay in control

[![Build and Publish Quarto Site](https://github.com/gdgaiforscience/Agents-on-HPC/actions/workflows/publish.yml/badge.svg)](https://github.com/gdgaiforscience/Agents-on-HPC/actions/workflows/publish.yml)

**ISC 2027 full-day tutorial (Monday 7 June 2027, Hamburg)** · Presenters: **Dr. Nathaniel (Nate) Butterworth** (Google) and **Daniel**

**Workshop website:** <https://gdgaiforscience.github.io/Agents-on-HPC/> · **Repository:** <https://github.com/gdgaiforscience/Agents-on-HPC>

![The six-stage job loop taught in Agents on HPC: Deploy, Analyze, Adjust, Verify, Scale, and Iterate inside a signed budget.](assets/workshop_banner.png)

A full-day, hands-on tutorial (**378 minutes hands-on / 90%**, **42 minutes live cluster demos / 10%**) for domain scientists and research software engineers who have run a few Bash, Slurm or PBS job scripts and now need to run a hundred times more. No prior experience with AI agents, scheduler administration or biology is assumed.

Every episode follows the same structure: a real-world hook, small runnable steps with a **check terminal** beside your **agent terminal**, expected outputs, a deterministic checkpoint, and collapsed troubleshooting.

## The scenario and the six-stage loop

One realistic workload runs through every episode: **100 messy marine metagenomics samples**—most small (~70 KB), **six about 600× larger** (46 MB), plus **one empty** and **two malformed** files disguised as normal in the manifest.

Across the morning, you put **three safeguards** in place—**fence** the agent's commands (`AGENTS.md`, permission lists, and a deterministic `PreToolUse` launch gate), **ground** it in real cluster facts and procedures (read-only Slurm MCP tools and a `SKILL.md` runbook), and **check** every stage independently inside a human-signed budget. Then you walk the six-stage loop once with the agent at your side, and finally let it close the loop inside your signed budget:

| Stage | The agent | You | Episode |
|:--|:--|:--|:--|
| **1 Deploy** | adapts a job script, validates it, submits one small baseline job | read the diff, approve the submission | [4. Deploy](sessions/04-deploy.qmd) |
| **2 Analyze** | waits politely, reads `sacct`, the log and the output | check its three witnesses against your own | [5. Analyze](sessions/05-analyze.qmd) |
| **3 Adjust** | changes `--mem` and `--time` by an explicit rule | check the arithmetic and diff | [6. Adjust & Verify](sessions/06-adjust-verify.qmd) |
| **4 Verify** | reruns and proves the result is unchanged | read one line: `IDENTICAL SCIENCE` | [6. Adjust & Verify](sessions/06-adjust-verify.qmd) |
| **5 Scale** | proves one task of the array, then launches 100, ten at a time | approve, then count outcomes | [7. Scale](sessions/07-scale.qmd) |
| **6 Iterate** | classifies failures, retries OOMs once, quarantines bad inputs, reports | sign a budget once; audit the log afterwards | [8. Iterate](sessions/08-iterate.qmd) |

- **Morning setup ([Episodes 0–3](sessions/00-setup.qmd)):** connect to your disposable GCP Slurm cluster (or laptop sandbox), meet your agent in ask-first mode, fence it, and ground it.
- **Self-contained afternoon extension ([16:30–17:25, OpenEvolve](bonus/index.qmd)):** evolve the hot Python k-mer loop for a 14× whole-task speedup (and discover why its 2.2× memory jump must re-enter the loop), then defeat reward hacking and thread oversubscription with a two-stage cascade evaluator.
- **Take it home ([Episode 9](sessions/09-contracts-teardown.qmd)):** turn the day into a machine-tested YAML contract for your home cluster, red-team it, and verify a clean zero-orphan teardown.

## Quick start

**Attendees** read [Your scenario](scenario.qmd) and begin at [Episode 0](sessions/00-setup.qmd), which covers three environments: your own Google Cloud project, a pre-warmed classroom seat, or a local laptop sandbox.

**Try the whole loop on a laptop in five minutes** with no cloud, no agent and no API key. The repository ships a stand-in scheduler (`sbatch`, `squeue`, `sacct`, `sinfo`, `scancel`, `srun`) that runs real job scripts locally and enforces `--mem` and `--time`. Requires Linux, macOS or WSL with Python 3.10+.

```bash
git clone https://github.com/gdgaiforscience/Agents-on-HPC.git ~/agents-on-hpc
cd ~/agents-on-hpc
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

source scripts/workshop_env.sh       # every new terminal: folder, Python, scheduler, $SCRATCH
python3 scripts/verify_setup.py      # zero-cost check; must end with "All required checks passed!"
bash scripts/catch_up.sh iterate     # replays Episodes 4 to 8 with plain commands
```

The last command generates 100 samples, submits the baseline smoke job, right-sizes it to `128M`, scales to a throttled 100-task array, retries the six `OUT_OF_MEMORY` jumbo tasks at `256M`, quarantines the three corrupt inputs (`ExitCode 2:0`), and ends with:

```text
RESULT: COMPLETE (3 quarantined, not processed)
```

## Website build & deployment (GitHub Pages)

The Quarto website builds and deploys automatically to <https://gdgaiforscience.github.io/Agents-on-HPC/> via [`.github/workflows/publish.yml`](.github/workflows/publish.yml):

- **On pull requests to `main`:** runs `scripts/check_docs.py`, checks that `prompts.qmd` matches the episodes (`scripts/build_prompt_library.py --check`), and runs `quarto render` to verify the site builds cleanly.
- **On pushes to `main` (or manual dispatch):** runs the same checks, renders `_site/`, and publishes it via GitHub Pages (`actions/upload-pages-artifact` + `actions/deploy-pages`).

**One-time repository setting:** in GitHub go to **Settings → Pages → Build and deployment → Source** and choose **GitHub Actions**.

## For instructors and maintainers

- [Pacing, live demos and room operations](instructor-notes.qmd) — minute-by-minute schedule, Live Demos 1–4, learner troubleshooting, and pre-workshop cluster checks.
- [Provisioning per-attendee Slurm clusters on Google Cloud](instructor-gcp-setup.qmd).
- [An agent on a shared cluster](agent-on-your-cluster.qmd) covers institutional rollout, environment modules, and scheduler-level enforcement for HPC staff.

After editing lessons, code, prompts or figures, run from the repository root:

```bash
source scripts/workshop_env.sh
python3 scripts/build_prompt_library.py      # sync prompts.qmd from the episodes (16 prompts)
python3 scripts/generate_figures.py          # regenerate workshop_banner.png and 11 figures
python3 scripts/check_docs.py                # links, fences, placeholders, 378 + 42 min budget
python3 -m pytest tests/test_workshop.py -q  # lab code, stand-in scheduler, launch gate, docs
quarto render                                # preview rendered website locally in _site/
```

## Repository layout

| Path | Contents |
|:--|:--|
| [`index.qmd`](index.qmd) | Overview, the six-stage loop, ISC 2027 schedule, and page conventions |
| [`scenario.qmd`](scenario.qmd) | Your project folder, the manual routine, where you want to get to, and the three safeguards that lie between |
| [`sessions/`](sessions/00-setup.qmd) | Episodes 0 to 9: set up, meet your agent, fence it, ground it, Deploy, Analyze, Adjust & Verify, Scale, Iterate (with signed budgets and ADK typed tool guards), and contract & teardown |
| [`bonus/`](bonus/index.qmd) | Self-contained extension (16:30–17:25): evolve the compute kernel with OpenEvolve (`B1`), then harden the evaluator against reward hacking (`B2`) |
| [`agent-on-your-cluster.qmd`](agent-on-your-cluster.qmd) | Finding, installing or providing an agent on a shared cluster, for users and HPC administrators |
| [`prompts.qmd`](prompts.qmd) | All 16 agent prompts of the day on one page (generated from the episodes) |
| [`reference.qmd`](reference.qmd), [`troubleshooting.qmd`](troubleshooting.qmd) | Cheat sheet (including Slurm and PBS side by side) and troubleshooting by symptom |
| [`instructor-notes.qmd`](instructor-notes.qmd), [`instructor-gcp-setup.qmd`](instructor-gcp-setup.qmd) | Minute-by-minute pacing, Live Demos 1–4, room operations, and GCP Slurm fleet runbook |
| [`labs/guardrails/`](labs/guardrails/AGENTS.md) | Site rules (`AGENTS.md`), permission lists (`settings.json`), the deterministic launch gate (`hpc_guard_hook.py`), and `hooks.json` |
| [`labs/grounding/`](labs/grounding/slurm_mcp_server.py) | Read-only Slurm MCP server, job-script auditor (`audit_job_script.py`), and the `slurm-job-array` skill |
| [`labs/pipeline/`](labs/pipeline/kmer_pipeline.py) | Messy 100-sample FASTQ generator, k-mer worker, Slurm and PBS scripts, Apptainer definition, and `check_results.py` |
| [`labs/triage/`](labs/triage/loop_budget.json) | `hpc-job-loop` skill, signable loop budget, simulated night-shift sweep fixture, and Google ADK `before_tool_callback` guard |
| [`labs/contracts/`](labs/contracts/contract_template.yaml) | Cluster agent contract template and red-team validator (`validate_contract.py`) |
| [`labs/bonus/`](labs/bonus/openevolve/initial_program.py) | OpenEvolve starter kernel, Gemini and local Gemma configs, cheating candidates, and hardened two-stage cascade evaluator |
| [`assets/`](assets/workshop_banner.png) | Hero banner and 11 Tufte-style figures generated from the runnable lab code |
| [`hpc_sandbox/`](hpc_sandbox/mini_slurm.py) | Local stand-in Slurm scheduler and Episode 2 incident detector |
| [`scripts/`](scripts/workshop_env.sh) | `workshop_env.sh`, `verify_setup.py`, `catch_up.sh`, and documentation/figure build scripts |
| [`gcp/`](gcp/student-slurm-cluster.yaml) | Google Cloud Cluster Toolkit blueprints, Packer image config, provisioning/teardown scripts, and fleet manager |
| [`tests/`](tests/test_workshop.py) | Automated offline verification suite (15 tests) |
| [`.github/workflows/publish.yml`](.github/workflows/publish.yml) | GitHub Actions CI check and automated Quarto build & publish pipeline to GitHub Pages |

## License

All teaching materials, scripts and Cluster Toolkit blueprints are released under the **MIT License**.
