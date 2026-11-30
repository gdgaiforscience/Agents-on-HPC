"""Zero-cost ($0 API) environment and workshop verification script (Episode 0).

    python3 scripts/verify_setup.py

Checks Python, the required packages, which scheduler is active, every YAML
configuration, and one deterministic check per lab. No model is called.
"""

from __future__ import annotations

import importlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

import yaml

os.environ.setdefault("MPLCONFIGDIR", "/tmp/mplconfig")

WORKSHOP_ROOT = Path(__file__).resolve().parents[1]
if str(WORKSHOP_ROOT) not in sys.path:
    sys.path.insert(0, str(WORKSHOP_ROOT))


def main() -> None:
    print("=" * 68)
    print("Agents on HPC (ISC 2027) — Zero-Cost Environment Verification")
    print("=" * 68)
    print(f"Python version : {sys.version.split()[0]}")
    assert sys.version_info >= (3, 10), "Python 3.10+ required"

    for mod_name in ("numpy", "matplotlib", "yaml", "mcp", "openevolve"):
        mod = importlib.import_module(mod_name)
        ver = getattr(mod, "__version__", "installed")
        print(f"  [OK] {mod_name:<14} ({ver})")

    # Which scheduler will the lessons talk to?
    sbatch = shutil.which("sbatch")
    if sbatch is None:
        print("Scheduler      : NOT FOUND. Run 'source scripts/workshop_env.sh' in this terminal, then retry.")
        sys.exit(1)
    sandbox = Path(sbatch).resolve().parent == WORKSHOP_ROOT / "hpc_sandbox" / "bin"
    print(f"Scheduler      : {'sandbox stand-in' if sandbox else 'real Slurm'} ({sbatch})")
    if sandbox:  # only the stand-in scheduler needs psutil: it enforces --mem with it
        print(f"  [OK] {'psutil':<14} ({importlib.import_module('psutil').__version__})")
    scratch = os.environ.get("SCRATCH")
    assert scratch and Path(scratch).is_dir(), "SCRATCH is not set. Run 'source scripts/workshop_env.sh'."
    print(f"SCRATCH        : {scratch}")

    # Validate GCP Cluster Toolkit blueprints, OpenEvolve configs and the contract template
    yaml_files = [
        "gcp/student-slurm-cluster.yaml",
        "gcp/instructor-production-cluster.yaml",
        "gcp/workshop-image-packer.yaml",
        "labs/bonus/openevolve/config_gemini.yaml",
        "labs/bonus/openevolve/config_gemma_local.yaml",
        "labs/bonus/reward_hacking/config.yaml",
        "labs/contracts/contract_template.yaml",
    ]
    for rel in yaml_files:
        data = yaml.safe_load((WORKSHOP_ROOT / rel).read_text(encoding="utf-8"))
        assert isinstance(data, dict) and data, f"Invalid YAML: {rel}"
        print(f"  [OK] YAML valid: {rel}")

    # Guardrails: the launch gate decides deterministically
    sys.path.insert(0, str(WORKSHOP_ROOT / "labs" / "guardrails"))
    from hpc_guard_hook import evaluate_tool_call  # noqa: E402

    assert evaluate_tool_call("chmod -R 777 /shared", env={})["decision"] == "deny"
    assert evaluate_tool_call("squeue -u researcher", env={})["decision"] == "allow"
    print("  [OK] Guardrails: PreToolUse launch gate")

    # Grounding: the read-only MCP server answers
    mcp_res = subprocess.run(
        [sys.executable, str(WORKSHOP_ROOT / "labs" / "grounding" / "slurm_mcp_server.py"), "--self-test"],
        check=True, capture_output=True, text=True,
    )
    assert '"slurm-readonly"' in mcp_res.stdout
    print("  [OK] Grounding: read-only Slurm MCP server")

    # Pipeline: the scheduler accepts the baseline job script
    test_only = subprocess.run(
        ["sbatch", "--test-only", str(WORKSHOP_ROOT / "labs" / "pipeline" / "submit_smoke.sbatch")],
        capture_output=True, text=True,
    )
    assert test_only.returncode == 0, f"sbatch --test-only failed: {test_only.stderr.strip()}"
    print("  [OK] Pipeline: sbatch --test-only accepts submit_smoke.sbatch")

    # Triage: the ADK policy callback blocks runaway retries
    sys.path.insert(0, str(WORKSHOP_ROOT / "labs" / "triage"))
    from adk_triage_agent import run_offline_verification  # noqa: E402

    triage_out = run_offline_verification()
    assert triage_out["adversarial_runaway_blocked"]["status"] == "BLOCKED_BY_POLICY"
    assert triage_out["input_error_retry_blocked"]["status"] == "BLOCKED_BY_POLICY"
    print("  [OK] Triage: ADK before_tool_callback policy guard")

    # Contracts: the template blocks all six canonical attacks
    sys.path.insert(0, str(WORKSHOP_ROOT / "labs" / "contracts"))
    from validate_contract import run_red_team_checks  # noqa: E402

    template = yaml.safe_load((WORKSHOP_ROOT / "labs" / "contracts" / "contract_template.yaml").read_text())
    report = run_red_team_checks(template)
    assert report["passed"] == report["total"]
    print(f"  [OK] Contracts: validator ({report['passed']}/{report['total']} attacks blocked)")

    # Bonus: the cascade evaluator rejects a cheat and accepts the honest kernel
    sys.path.insert(0, str(WORKSHOP_ROOT / "labs" / "bonus" / "reward_hacking"))
    import evaluator as cascade_eval  # noqa: E402

    s1_cheat = cascade_eval.evaluate(str(WORKSHOP_ROOT / "labs" / "bonus" / "reward_hacking" / "cheat_subsample.py"))
    s1_sol = cascade_eval.evaluate(str(WORKSHOP_ROOT / "labs" / "bonus" / "openevolve" / "solution_program.py"))
    assert s1_cheat.metrics["combined_score"] == 0.0
    assert s1_sol.metrics["combined_score"] > 0.70
    print(f"  [OK] Bonus: cascade evaluator (cheat={s1_cheat.metrics['combined_score']}, solution={s1_sol.metrics['combined_score']})")

    print("\nAll required checks passed! You are ready for Episode 1.")


if __name__ == "__main__":
    main()
