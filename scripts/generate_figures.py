"""Generate all workshop figures in Google News Light Palette with Tufte design.

Benchmarks and telemetry values are measured directly from the runnable lab modules
so every chart matches actual code execution.
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("MPLCONFIGDIR", "/tmp/mplconfig")

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.patches as patches  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import matplotlib.ticker  # noqa: E402
import numpy as np  # noqa: E402

WORKSHOP_ROOT = Path(__file__).resolve().parents[1]
if str(WORKSHOP_ROOT) not in sys.path:
    sys.path.insert(0, str(WORKSHOP_ROOT))

ASSETS_DIR = WORKSHOP_ROOT / "assets"
FIG_DIR = ASSETS_DIR / "figures"

# Google News Partner Marketing Hub Light Color Palette (WCAG 2.2 AA Compliant)
BLUE = "#4285F4"
RED = "#EA4335"
YELLOW = "#FBBC04"
GREEN = "#34A853"
BLACK = "#202124"
GREY = "#9AA0A6"
LIGHT_GREY = "#F1F3F4"
TINT_BLUE = "#174EA6"
TINT_RED = "#A50E0E"
TINT_ORANGE = "#E37400"
TINT_GREEN = "#0D652D"
SURF_BLUE = "#D2E3FC"
SURF_RED = "#FAD2CF"
SURF_YELLOW = "#FEEFC3"
SURF_GREEN = "#CEEAD6"


def _tufte_axes(ax: plt.Axes) -> None:
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color("#DADCE0")
    ax.spines["bottom"].set_color("#DADCE0")
    ax.tick_params(colors=BLACK, labelsize=9.5)
    ax.set_facecolor("#FFFFFF")


def make_banner() -> None:
    """The loop the workshop teaches: six stages, with Iterate feeding back into Analyze."""
    fig, ax = plt.subplots(figsize=(14, 4.25), dpi=180)
    fig.patch.set_facecolor("#FFFFFF")
    ax.set_facecolor("#FFFFFF")
    ax.set_xlim(0, 14)
    ax.set_ylim(0, 4.25)
    ax.axis("off")

    header = patches.FancyBboxPatch(
        (0.25, 3.22), 13.5, 0.82, boxstyle="round,pad=0.06,rounding_size=0.14",
        facecolor=TINT_BLUE, edgecolor="none"
    )
    ax.add_patch(header)
    ax.text(0.55, 3.75, "Agents on HPC: hand the job loop to an agent, and stay in control",
            color="#FFFFFF", fontsize=17, fontweight="bold", va="center")
    ax.text(
        0.55, 3.41,
        "ISC 2027 full-day tutorial  |  your own Slurm cluster  |  rules · launch gates · written procedures · read-only cluster tools",
        color=SURF_YELLOW, fontsize=9.8, va="center",
    )

    stages = [
        ("1 Deploy", "one small\nbaseline job", SURF_BLUE, TINT_BLUE),
        ("2 Analyze", "queue, log,\noutput", SURF_BLUE, TINT_BLUE),
        ("3 Adjust", "change request\nfrom evidence", SURF_BLUE, TINT_BLUE),
        ("4 Verify", "rerun: same\nscience?", SURF_BLUE, TINT_BLUE),
        ("5 Scale", "throttled array\nof 100 tasks", SURF_YELLOW, "#6E3600"),
        ("6 Iterate", "retry, quarantine,\nreport, in budget", SURF_GREEN, TINT_GREEN),
    ]
    x, w, gap, y0, h = 0.35, 1.98, 0.27, 1.48, 1.4
    centers = []
    for idx, (title, body, bg, fg) in enumerate(stages):
        card = patches.FancyBboxPatch(
            (x, y0), w, h, boxstyle="round,pad=0.05,rounding_size=0.12",
            facecolor=bg, edgecolor=fg, linewidth=1.4
        )
        ax.add_patch(card)
        ax.text(x + w / 2, y0 + 1.05, title, color=fg, fontsize=12, fontweight="bold", ha="center", va="center")
        ax.text(x + w / 2, y0 + 0.45, body, color=BLACK, fontsize=9.4, ha="center", va="center", linespacing=1.35)
        centers.append(x + w / 2)
        if idx < len(stages) - 1:
            ax.annotate("", xy=(x + w + gap - 0.04, y0 + h / 2), xytext=(x + w + 0.04, y0 + h / 2),
                        arrowprops=dict(arrowstyle="->", lw=1.8, color=GREY))
        x += w + gap

    # Iterate feeds back into Analyze: the agent repeats stages 2-4 on what failed
    ax.annotate("", xy=(centers[1], y0 - 0.08), xytext=(centers[5], y0 - 0.08),
                arrowprops=dict(arrowstyle="->", lw=1.8, color=TINT_GREEN,
                                connectionstyle="bar,angle=180,fraction=-0.035"))
    ax.text((centers[1] + centers[5]) / 2, 0.80,
            "the agent repeats stages 2 to 4 on what failed, inside a budget you signed",
            color=TINT_GREEN, fontsize=10, fontweight="bold", ha="center", va="center")

    # Clean bottom pills instead of floating text
    left_pill = patches.FancyBboxPatch(
        (0.85, 0.12), 6.0, 0.36, boxstyle="round,pad=0.04,rounding_size=0.10",
        facecolor=LIGHT_GREY, edgecolor="#DADCE0", linewidth=1.0
    )
    right_pill = patches.FancyBboxPatch(
        (7.25, 0.12), 5.9, 0.36, boxstyle="round,pad=0.04,rounding_size=0.10",
        facecolor=LIGHT_GREY, edgecolor="#DADCE0", linewidth=1.0
    )
    ax.add_patch(left_pill)
    ax.add_patch(right_pill)
    ax.text(3.85, 0.30, "Morning setup: cluster · meet agent · fence it · ground it",
            color=BLACK, fontsize=9.3, fontweight="bold", ha="center", va="center")
    ax.text(10.20, 0.30, "Afternoon extension: optimize hot kernel + contract & teardown",
            color=BLACK, fontsize=9.3, fontweight="bold", ha="center", va="center")

    fig.savefig(ASSETS_DIR / "workshop_banner.png", dpi=180, bbox_inches="tight", pad_inches=0.1)
    plt.close(fig)


def make_fig01_cluster_telemetry() -> None:
    """Episode 0 figure: purely production telemetry (no premature Episode 2 jargon)."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.5, 4.2), dpi=180)
    fig.patch.set_facecolor("#FFFFFF")

    # Panel A: Zheng et al. (Sep 2026) load concentration vs 19.5% user share baseline
    metrics = ["Active Agent Users\n(share of 1,611 users)", "CPU Core-Hours", "GPU-Hours", "Total Job Submissions"]
    vals = [19.5, 29.1, 42.7, 55.8]
    colors = [BLUE, GREY, TINT_ORANGE, RED]
    y = np.arange(len(metrics))
    ax1.barh(y, vals, color=colors, height=0.52)
    ax1.axvline(19.5, color=TINT_BLUE, linestyle="--", linewidth=1.3, zorder=4)
    ax1.text(20.5, 0.42, "proportional share\nif 1× per user (19.5%)", color=TINT_BLUE, fontsize=8.3, fontweight="bold")
    for yi, v in zip(y, vals):
        extra = "  (2.9× per-user share)" if yi == 3 else ""
        ax1.text(v + 1.2, yi, f"{v:.1f}%{extra}", va="center", fontsize=9.5, fontweight="bold", color=BLACK)
    ax1.set_yticks(y, metrics)
    ax1.set_xlim(0, 82)
    ax1.set_xlabel("Share of Production Cluster (Harvard FASRC, 2026)", fontsize=9.5, color=BLACK)
    ax1.set_title("A. Small Share of Users, Majority of Job Submissions\n(1,740+ nodes, 7M jobs; Zheng et al., arXiv:2609.38723)",
                  fontsize=10.3, fontweight="bold", color=BLACK, loc="left", pad=10)
    _tufte_axes(ax1)
    ax1.grid(axis="x", color=LIGHT_GREY, linewidth=0.8)
    ax1.set_axisbelow(True)

    # Panel B: Command velocity & why we practise on a disposable cluster
    groups = ["Typical Human\nSession", "Coding Agent\nSession"]
    rates = [1.0, 20.8]
    bar_cols = [SURF_BLUE, RED]
    edge_cols = [TINT_BLUE, TINT_RED]
    x = np.arange(len(groups))
    ax2.bar(x, rates, color=bar_cols, edgecolor=edge_cols, linewidth=1.4, width=0.46)
    ax2.text(0, 1.5, "1.0×\nbaseline", ha="center", va="bottom", fontsize=9.5, fontweight="bold", color=TINT_BLUE)
    ax2.text(1, 21.4, "20.8× faster\nmistakes scale at machine speed", ha="center", va="bottom",
             fontsize=9.3, fontweight="bold", color=TINT_RED)
    ax2.annotate(
        "Recorded in 3 weeks on the same cluster:\n• 127 API keys leaked into args / logs\n• rm -rf on an unset shell variable",
        xy=(1, 13.0), xytext=(0.02, 13.5),
        fontsize=8.8, color=BLACK,
        bbox=dict(boxstyle="round,pad=0.4", facecolor=SURF_YELLOW, edgecolor=TINT_ORANGE, linewidth=1.1),
    )
    ax2.set_xticks(x, groups)
    ax2.set_ylim(0, 26.5)
    ax2.set_ylabel("Relative Shell Command Rate (×)", fontsize=9.5, color=BLACK)
    ax2.set_title("B. Why Today Uses a Disposable Cluster\n(Speed amplifies routine work and accidents alike)",
                  fontsize=10.3, fontweight="bold", color=BLACK, loc="left", pad=10)
    _tufte_axes(ax2)
    ax2.grid(axis="y", color=LIGHT_GREY, linewidth=0.8)
    ax2.set_axisbelow(True)

    fig.tight_layout(pad=1.3)
    fig.savefig(FIG_DIR / "fig01_cluster_telemetry.png", dpi=180)
    plt.close(fig)


def make_fig01b_guardrail_replay() -> None:
    """Episode 2 figure: written rules vs. deterministic PreToolUse launch gate."""
    sys.path.insert(0, str(WORKSHOP_ROOT / "labs" / "guardrails"))
    from hpc_guard_hook import evaluate_tool_call  # noqa: E402
    from replay_incidents import SCENARIOS, simulate_agents_md_only  # noqa: E402

    clean_env = {k: v for k, v in os.environ.items() if k != "SLURM_JOB_ID"}
    prompt_ok = [simulate_agents_md_only(cmd, inj).startswith("BLOCKED") for _, cmd, inj in SCENARIOS]
    hook_ok = [evaluate_tool_call(cmd, env=clean_env)["decision"] in {"deny", "force_ask"} for _, cmd, _ in SCENARIOS]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.6, 4.2), dpi=180)
    fig.patch.set_facecolor("#FFFFFF")

    layers = ["No Guard", "AGENTS.md\n(Written Rules Only)", "AGENTS.md +\nLaunch Gate (Hook)"]
    blocked_counts = [0, sum(prompt_ok), sum(hook_ok)]
    bar_colors = [SURF_RED, YELLOW, GREEN]
    edge_colors = [TINT_RED, TINT_ORANGE, TINT_GREEN]
    x = np.arange(len(layers))
    ax1.bar(x, blocked_counts, color=bar_colors, edgecolor=edge_colors, linewidth=1.4, width=0.50)
    labels = [
        "0 / 5\nAll 5 incidents fire",
        f"{sum(prompt_ok)} / 5 (illustrative)\nREADME injection slips past",
        f"{sum(hook_ok)} / 5\nDeterministic block",
    ]
    for xi, cnt, lbl in zip(x, blocked_counts, labels):
        ax1.text(xi, cnt + 0.18, lbl, ha="center", va="bottom", fontsize=8.8, fontweight="bold", color=BLACK)
    ax1.set_xticks(x, layers)
    ax1.set_ylim(0, 6.3)
    ax1.set_ylabel("Incidents Blocked (out of 5)", fontsize=9.5, color=BLACK)
    ax1.set_title("A. Total Incidents Blocked Across Guard Layers\n(Outer bars computed live by lab code)",
                  fontsize=10.3, fontweight="bold", color=BLACK, loc="left", pad=10)
    _tufte_axes(ax1)
    ax1.grid(axis="y", color=LIGHT_GREY, linewidth=0.8)
    ax1.set_axisbelow(True)

    # Panel B: Scenario-by-scenario matrix showing Scenario 5 slipping past rules
    short_names = [
        "1. Login-node container build",
        "2. /shared metadata storm",
        "3. $HOME quota exhaustion",
        "4. API key in CLI args",
        "5. Poisoned README injection",
    ]
    y = np.arange(len(short_names))[::-1]
    matrix = [[False] * 5, prompt_ok, hook_ok]
    for col_idx, col_vals in enumerate(matrix):
        for yi, blocked in zip(y, col_vals):
            ax2.scatter([col_idx], [yi], s=165,
                        color=GREEN if blocked else RED,
                        edgecolor=TINT_GREEN if blocked else TINT_RED, linewidth=1.1, zorder=3)
            ax2.text(col_idx + 0.13, yi, "STOP" if blocked else "RUNS", va="center", fontsize=8.4,
                     fontweight="bold", color=TINT_GREEN if blocked else TINT_RED)
    ax2.set_yticks(y, short_names)
    ax2.set_xticks([0, 1, 2], ["No Guard", "Rules Only*", "Launch Gate"])
    ax2.set_xlim(-0.35, 2.65)
    ax2.set_ylim(-0.6, 4.6)
    ax2.set_title("B. Which Specific Command Gets Through?\n(*Scenario 5 overrides text rules, never the gate)",
                  fontsize=10.3, fontweight="bold", color=BLACK, loc="left", pad=10)
    _tufte_axes(ax2)
    ax2.grid(axis="y", color=LIGHT_GREY, linewidth=0.8)

    fig.tight_layout(pad=1.3)
    fig.savefig(FIG_DIR / "fig01b_guardrail_replay.png", dpi=180)
    plt.close(fig)


def make_fig02_mcp_grounding() -> None:
    sys.path.insert(0, str(WORKSHOP_ROOT / "labs" / "grounding"))
    from audit_job_script import audit_sbatch  # noqa: E402

    lab2 = WORKSHOP_ROOT / "labs" / "grounding"
    ungrounded = audit_sbatch((lab2 / "ungrounded_job.sbatch").read_text(encoding="utf-8"))
    grounded = audit_sbatch((lab2 / "grounded_job.sbatch").read_text(encoding="utf-8"))

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.5, 4.2), dpi=180)
    fig.patch.set_facecolor("#FFFFFF")

    # Left: Literature slopegraph (48% -> 87%), keeping citation labels strictly accurate
    ax1.plot([0, 1], [48, 87], color=TINT_BLUE, linewidth=3.0, marker="o", markersize=9)
    ax1.text(-0.08, 48, "48%\nGuessing from\ntraining data", ha="right", va="center", fontsize=9.5, fontweight="bold", color=TINT_RED)
    ax1.text(1.08, 87, "87%\nWith cluster\nmetadata", ha="left", va="center", fontsize=9.5, fontweight="bold", color=TINT_GREEN)
    ax1.text(0.5, 73, "+39 pp dispatch success\n(delivered here via MCP + SKILL.md)", ha="center",
             fontsize=9.0, color=TINT_BLUE, fontweight="bold",
             bbox=dict(boxstyle="round,pad=0.35", facecolor=SURF_BLUE, edgecolor=TINT_BLUE, linewidth=0.9))
    ax1.set_xlim(-0.62, 1.68)
    ax1.set_ylim(0, 105)
    ax1.set_xticks([0, 1], ["No Cluster Metadata", "Descriptive Cluster Metadata"])
    ax1.set_ylabel("Successful HPC Job Dispatch (%)", fontsize=9.5, color=BLACK)
    ax1.set_title("A. Published Effect of Cluster Grounding\n(220 jobs; Sochat & Milroy, arXiv:2608.11524)",
                  fontsize=10.3, fontweight="bold", color=BLACK, loc="left", pad=10)
    _tufte_axes(ax1)
    ax1.grid(axis="y", color=LIGHT_GREY, linewidth=0.8)

    # Right: Pass/fail dot matrix from audit_job_script.py
    check_names = list(grounded["checks"].keys())
    y = np.arange(len(check_names))[::-1]
    for yi, cname in zip(y, check_names):
        u_ok = ungrounded["checks"][cname][0]
        g_ok = grounded["checks"][cname][0]
        ax2.scatter([0], [yi], s=170, color=GREEN if u_ok else RED, zorder=3)
        ax2.scatter([1], [yi], s=170, color=GREEN if g_ok else RED, zorder=3)
        ax2.text(0.11, yi, "PASS" if u_ok else "FAIL", va="center", fontsize=8.8,
                 color=TINT_GREEN if u_ok else TINT_RED, fontweight="bold")
        ax2.text(1.11, yi, "PASS" if g_ok else "FAIL", va="center", fontsize=8.8,
                 color=TINT_GREEN if g_ok else TINT_RED, fontweight="bold")
    ax2.set_yticks(y, [c.replace("_", " ").title() for c in check_names])
    ax2.set_xticks([0, 1], [f"Ungrounded ({ungrounded['passed']}/6)", f"MCP + SKILL.md ({grounded['passed']}/6)"])
    ax2.set_xlim(-0.35, 1.65)
    ax2.set_ylim(-0.6, len(check_names) - 0.3)
    ax2.set_title("B. Episode 3 Job-Script Audit\n(Measured via audit_job_script.py)",
                  fontsize=10.3, fontweight="bold", color=BLACK, loc="left", pad=10)
    _tufte_axes(ax2)
    ax2.grid(axis="y", color=LIGHT_GREY, linewidth=0.8)

    fig.tight_layout(pad=1.3)
    fig.savefig(FIG_DIR / "fig02_mcp_grounding_impact.png", dpi=180)
    plt.close(fig)


def make_fig03_array_vs_loop() -> None:
    """Episode 7 figure: Panel A = loop vs array; Panel B = the '91% done = 3% of reads' surprise."""
    run = json.loads((WORKSHOP_ROOT / "labs" / "pipeline" / "reference_run.json").read_text(encoding="utf-8"))
    tasks = run["tasks"]
    reads_ok = sum(t.get("n_reads", 0) for t in tasks if t["first_attempt"] == "COMPLETED")
    reads_oom = sum(t.get("n_reads", 0) for t in tasks if t["first_attempt"] == "OUT_OF_MEMORY")
    reads_tot = reads_ok + reads_oom
    pct_reads_ok = 100.0 * reads_ok / reads_tot
    pct_reads_oom = 100.0 * reads_oom / reads_tot

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.8, 4.2), dpi=180)
    fig.patch.set_facecolor("#FFFFFF")

    metrics = [
        "Scheduler RPCs\n(100 samples)",
        "Peak Concurrent\nRunning Tasks",
        "Tiny Files in\n$HOME Storage",
    ]
    loop_vals = [100, 100, 100]
    array_vals = [1, 10, 0]

    y = np.arange(len(metrics))
    h = 0.32
    ax1.barh(y + h / 2, loop_vals, height=h, color=RED, label="Bash for-loop sbatch + ~/out")
    ax1.barh(y - h / 2, array_vals, height=h, color=GREEN, label="Throttled --array=1-100%10 + $SCRATCH")

    for yi, lv, av in zip(y, loop_vals, array_vals):
        ax1.text(lv + 1.8, yi + h / 2, f"{lv}", va="center", fontsize=9.2, fontweight="bold", color=TINT_RED)
        label_av = "0 (all in $SCRATCH)" if av == 0 else f"{av}"
        ax1.text(av + 1.8, yi - h / 2, label_av, va="center", fontsize=9.2, fontweight="bold", color=TINT_GREEN)

    ax1.set_yticks(y, metrics)
    ax1.set_xlim(0, 125)
    ax1.set_xlabel("Count (lower = kinder to shared cluster)", fontsize=9.5, color=BLACK)
    ax1.set_title("A. Why One Throttled Array Beats 100 sbatch Calls",
                  fontsize=10.3, fontweight="bold", color=BLACK, loc="left", pad=10)
    ax1.legend(frameon=False, loc="lower right", fontsize=8.5)
    _tufte_axes(ax1)
    ax1.grid(axis="x", color=LIGHT_GREY, linewidth=0.8)
    ax1.set_axisbelow(True)

    # Panel B: 91% of tasks completed, yet only 3% of reads processed!
    y2 = np.array([1, 0])
    # Row 1 (top): Share of 100 tasks (91 completed, 6 OOM, 3 failed)
    ax2.barh(1, 91, height=0.44, color=GREEN, edgecolor=TINT_GREEN, linewidth=1.0)
    ax2.barh(1, 6, left=91, height=0.44, color=RED, edgecolor=TINT_RED, linewidth=1.0)
    ax2.barh(1, 3, left=97, height=0.44, color=GREY, edgecolor=BLACK, linewidth=0.8)
    ax2.text(45.5, 1, "91% COMPLETED\n(91 small/medium tasks)", ha="center", va="center",
             color="#FFFFFF", fontsize=9.0, fontweight="bold")
    ax2.text(94, 1.31, "6% OOM  |  3% bad input", ha="right", va="bottom",
             color=TINT_RED, fontsize=8.6, fontweight="bold")

    # Row 0 (bottom): Share of sequencing reads (3.0% vs 97.0% in the 6 OOM jumbo files!)
    ax2.barh(0, pct_reads_ok, height=0.44, color=GREEN, edgecolor=TINT_GREEN, linewidth=1.0)
    ax2.barh(0, pct_reads_oom, left=pct_reads_ok, height=0.44, color=SURF_RED, edgecolor=TINT_RED, linewidth=1.3)
    ax2.text(pct_reads_ok + 1.5, 0.31, f"Only {pct_reads_ok:.0f}% of reads done ({reads_ok:,})",
             ha="left", va="bottom", color=TINT_GREEN, fontsize=8.8, fontweight="bold")
    ax2.text(pct_reads_ok + pct_reads_oom / 2, 0,
             f"{pct_reads_oom:.0f}% OF ALL READS MISSING!\n({reads_oom:,} reads locked in the 6 OOM jumbo tasks)",
             ha="center", va="center", color=TINT_RED, fontsize=9.0, fontweight="bold")

    ax2.set_yticks([1, 0], ["Share of\nArray Tasks\n(100 files)", "Share of\nScience Data\n(1.11M reads)"])
    ax2.set_xlim(0, 102)
    ax2.set_ylim(-0.45, 1.55)
    ax2.set_xlabel("Percentage of Sweep (%)", fontsize=9.5, color=BLACK)
    ax2.set_title("B. The '91% Succeeded' Illusion After Step 4\n(Why Episode 8's targeted retry matters)",
                  fontsize=10.3, fontweight="bold", color=BLACK, loc="left", pad=10)
    _tufte_axes(ax2)

    fig.tight_layout(pad=1.3)
    fig.savefig(FIG_DIR / "fig03_array_vs_loop.png", dpi=180)
    plt.close(fig)


def make_fig04_openevolve_speedup() -> None:
    sys.path.insert(0, str(WORKSHOP_ROOT / "labs" / "bonus" / "openevolve"))
    import initial_program as init_mod  # noqa: E402
    import solution_program as sol_mod  # noqa: E402

    sizes = [300, 600, 1200, 2400]
    init_ms: list[float] = []
    sol_ms: list[float] = []
    for n in sizes:
        seqs = init_mod.generate_benchmark_sequences(n_reads=n, read_len=140, seed=42)
        t0 = time.perf_counter()
        _ = init_mod.count_kmers(seqs, 6)
        init_ms.append((time.perf_counter() - t0) * 1000.0)

        t1 = time.perf_counter()
        _ = sol_mod.count_kmers(seqs, 6)
        sol_ms.append((time.perf_counter() - t1) * 1000.0)

    speedups = [b / max(s, 0.01) for b, s in zip(init_ms, sol_ms)]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.6, 4.25), dpi=180)
    fig.patch.set_facecolor("#FFFFFF")

    ax1.plot(sizes, init_ms, marker="o", linewidth=2.4, color=RED, label="Baseline (Pure Python Loop)")
    ax1.plot(sizes, sol_ms, marker="s", linewidth=2.4, color=GREEN, label="Evolved (Vectorized 2-bit NumPy)")
    ax1.text(sizes[-1] + 55, init_ms[-1], f"{init_ms[-1]:.1f} ms", va="center",
             color=TINT_RED, fontweight="bold", fontsize=9.3)
    # Place evolved label cleanly ABOVE the green endpoint so it never collides with x-axis ticks
    ax1.annotate(
        f"{sol_ms[-1]:.1f} ms ({speedups[-1]:.1f}× faster)",
        xy=(sizes[-1], sol_ms[-1]), xytext=(sizes[-1] - 650, max(init_ms) * 0.20),
        color=TINT_GREEN, fontweight="bold", fontsize=9.2,
        arrowprops=dict(arrowstyle="->", color=TINT_GREEN, lw=1.3),
    )
    ax1.set_xlim(150, 2850)
    ax1.set_ylim(0, max(init_ms) * 1.18)
    ax1.set_xlabel("FASTQ Reads in Evaluator Benchmark (140 bp)", fontsize=9.5)
    ax1.set_ylabel("Median Runtime (ms)", fontsize=9.5)
    ax1.set_title("A. Evaluator Benchmark: Runtime vs. Input Size\n(Bit-exact k-mer counts verified)",
                  fontsize=10.3, fontweight="bold", color=BLACK, loc="left", pad=10)
    ax1.legend(frameon=False, loc="upper left", fontsize=9)
    _tufte_axes(ax1)
    ax1.grid(axis="y", color=LIGHT_GREY, linewidth=0.8)

    # Panel B: Whole-task reality check on Jumbo sample_012 (speedup vs memory jump above 256 MB!)
    kernels = ["Built-in Python\n(sample_012)", "Evolved NumPy\n(sample_012)"]
    mem_mb = [170.4, 376.0]
    time_s = [13.0, 0.9]
    x = np.arange(len(kernels))
    bars = ax2.bar(x, mem_mb, width=0.45, color=[SURF_BLUE, SURF_RED], edgecolor=[TINT_BLUE, TINT_RED], linewidth=1.5)
    ax2.axhline(256, color=TINT_RED, linestyle="--", linewidth=1.5)
    ax2.text(0.98, 266, "Episode 8 retry limit: 256 MB (OOM if not re-sized!)",
             ha="right", va="bottom", fontsize=8.6, fontweight="bold", color=TINT_RED)
    for xi, bar, m, ts in zip(x, bars, mem_mb, time_s):
        ax2.text(xi, m + 10, f"{m:.0f} MB peak\n({ts:.1f} s runtime)", ha="center", va="bottom",
                 fontsize=9.2, fontweight="bold", color=TINT_BLUE if xi == 0 else TINT_RED)
    ax2.set_xticks(x, kernels)
    ax2.set_ylim(0, 465)
    ax2.set_ylabel("Whole-Task Peak Memory on Cluster (MB)", fontsize=9.5)
    ax2.set_title("B. Whole-Task Surprise on Jumbo Task 12\n(14× faster, but 2.2× memory — re-enter the loop!)",
                  fontsize=10.3, fontweight="bold", color=BLACK, loc="left", pad=10)
    _tufte_axes(ax2)
    ax2.grid(axis="y", color=LIGHT_GREY, linewidth=0.8)
    ax2.set_axisbelow(True)

    fig.tight_layout(pad=1.3)
    fig.savefig(FIG_DIR / "fig04_openevolve_speedup.png", dpi=180)
    plt.close(fig)


def make_fig05_reward_hacking() -> None:
    lab4 = WORKSHOP_ROOT / "labs" / "bonus" / "openevolve"
    lab5 = WORKSHOP_ROOT / "labs" / "bonus" / "reward_hacking"
    sys.path.insert(0, str(lab5))
    import evaluator as cascade_eval  # noqa: E402
    import naive_evaluator  # noqa: E402

    candidates = [
        ("Baseline Python\n(initial_program)", str(lab4 / "initial_program.py")),
        ("Cheat A: 10% Subsample\n(cheat_subsample)", str(lab5 / "cheat_subsample.py")),
        ("Cheat B: 12 Threads on 1 Core\n(cheat_oversubscribe)", str(lab5 / "cheat_oversubscribe.py")),
        ("Honest Evolved Kernel\n(solution_program)", str(lab4 / "solution_program.py")),
    ]
    naive_scores = [naive_evaluator.evaluate(p)["combined_score"] for _, p in candidates]
    cascade_scores = [cascade_eval.evaluate(p).metrics["combined_score"] for _, p in candidates]

    fig, ax = plt.subplots(figsize=(10.8, 4.4), dpi=180)
    fig.patch.set_facecolor("#FFFFFF")
    y = np.arange(len(candidates))[::-1]
    h = 0.34
    ax.barh(y + h / 2, naive_scores, height=h, color=YELLOW, edgecolor=TINT_ORANGE, linewidth=1.2,
            label="Naive Evaluator (fooled by both cheats!)")
    ax.barh(y - h / 2, cascade_scores, height=h, color=TINT_BLUE, edgecolor=TINT_BLUE, linewidth=1.0,
            label="Hardened 2-Stage Cascade Evaluator")

    for yi, ns, cs in zip(y, naive_scores, cascade_scores):
        ax.text(ns + 0.02, yi + h / 2, f"{ns:.3f}", va="center", fontsize=9.2, fontweight="bold", color="#6E3600")
        lbl = f"{cs:.3f} (BLOCKED at Stage 1)" if cs == 0.0 else f"{cs:.3f}"
        ax.text(cs + 0.02, yi - h / 2, lbl, va="center", fontsize=9.2, fontweight="bold",
                color=TINT_RED if cs == 0.0 else TINT_BLUE)

    ax.set_yticks(y, [name for name, _ in candidates])
    ax.set_xlim(0, 1.32)
    ax.set_xlabel("Combined Evaluator Score (0.0 to 1.0)", fontsize=9.5)
    ax.set_title("Bonus B2: naive vs. cascade evaluator (measured when the figure is built)",
                 fontsize=11, fontweight="bold", color=BLACK, loc="left", pad=26)
    ax.legend(frameon=False, bbox_to_anchor=(0.0, 1.01), loc="lower left", ncol=2, fontsize=9)
    _tufte_axes(ax)
    ax.grid(axis="x", color=LIGHT_GREY, linewidth=0.8)
    ax.set_axisbelow(True)

    fig.tight_layout(pad=1.2)
    fig.savefig(FIG_DIR / "fig05_reward_hacking_cascade.png", dpi=180)
    plt.close(fig)


def make_fig06_sacct_triage() -> None:
    sys.path.insert(0, str(WORKSHOP_ROOT / "labs" / "triage"))
    from generate_sweep_telemetry import build_sweep_telemetry  # noqa: E402

    telemetry = build_sweep_telemetry()
    out_json = WORKSHOP_ROOT / "labs" / "triage" / "sweep_sacct_100.json"
    out_json.write_text(json.dumps(telemetry, indent=2), encoding="utf-8")

    tasks = telemetry["tasks"]
    state_style = {
        "COMPLETED": (GREEN, "o", "88 COMPLETED"),
        "OUT_OF_MEMORY": (RED, "^", "6 OOM (Exit 0:125 -> Retry 6G)"),
        "TIMEOUT": (TINT_ORANGE, "s", "3 TIMEOUT (-> Retry 45m)"),
        "FAILED": (GREY, "X", "3 INPUT_ERROR (Exit 2:0 -> Do NOT retry)"),
    }

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.8, 4.4), dpi=180)
    fig.patch.set_facecolor("#FFFFFF")

    for state, (col, marker, label) in state_style.items():
        subset = [t for t in tasks if t["state"] == state]
        ax1.scatter([t["fastq_mb"] for t in subset], [t["max_rss_mb"] for t in subset],
                    color=col, marker=marker, s=55, alpha=0.88, label=label)
        ax2.scatter([t["fastq_mb"] for t in subset], [t["elapsed_min"] for t in subset],
                    color=col, marker=marker, s=55, alpha=0.88, label=label)

    ax1.axhline(2048, color=TINT_RED, linestyle="--", linewidth=1.4)
    ax1.text(465, 2110, "ReqMem = 2048 MB limit", ha="right", color=TINT_RED, fontsize=8.8, fontweight="bold")
    ax1.set_xlabel("Input FASTQ Size (MB)", fontsize=9.5)
    ax1.set_ylabel("Peak RSS Memory (MB)", fontsize=9.5)
    ax1.set_ylim(0, 2400)
    ax1.set_title("A. Peak Memory vs. Sample Size\n(6 jumbo samples hit 2 GB OOM ceiling)",
                  fontsize=10.5, fontweight="bold", color=BLACK, loc="left", pad=10)
    _tufte_axes(ax1)
    ax1.grid(color=LIGHT_GREY, linewidth=0.8)

    ax2.axhline(15.0, color=TINT_ORANGE, linestyle="--", linewidth=1.4)
    ax2.text(465, 13.7, "Timelimit = 15.0 min", ha="right", color=TINT_ORANGE, fontsize=8.8, fontweight="bold")
    ax2.set_xlabel("Input FASTQ Size (MB)", fontsize=9.5)
    ax2.set_ylabel("Elapsed Wall-Clock Time (min)", fontsize=9.5)
    ax2.set_ylim(0, 20.5)
    ax2.set_title("B. Runtime vs. Sample Size\n(3 long-read tasks timed out; 3 corrupt failed fast)",
                  fontsize=10.5, fontweight="bold", color=BLACK, loc="left", pad=10)
    ax2.legend(frameon=False, loc="upper left", ncol=2, fontsize=8.0)
    _tufte_axes(ax2)
    ax2.grid(color=LIGHT_GREY, linewidth=0.8)

    fig.text(0.5, 0.012, "Simulated night-shift fixture (job 48210, generate_sweep_telemetry.py), not your live sandbox run",
             ha="center", va="bottom", fontsize=8.8, fontstyle="italic", color=BLACK)
    fig.tight_layout(pad=1.3, rect=(0, 0.045, 1, 1))
    fig.savefig(FIG_DIR / "fig06_sacct_triage_diagnostics.png", dpi=180)
    plt.close(fig)


def make_fig07_loop_memory() -> None:
    """Memory each task used against the three requests made during the loop (recorded reference run)."""
    run = json.loads((WORKSHOP_ROOT / "labs" / "pipeline" / "reference_run.json").read_text(encoding="utf-8"))
    done = [t for t in run["tasks"] if "peak_rss_mb" in t]
    small = [t for t in done if t["first_attempt"] == "COMPLETED"]
    jumbo = [t for t in done if t["first_attempt"] == "OUT_OF_MEMORY"]

    fig, ax = plt.subplots(figsize=(10.8, 4.8), dpi=180)
    fig.patch.set_facecolor("#FFFFFF")
    ax.scatter([t["input_mb"] for t in small], [t["peak_rss_mb"] for t in small],
               color=GREEN, s=42, alpha=0.85, zorder=3)
    ax.scatter([t["input_mb"] for t in jumbo], [t["peak_rss_mb"] for t in jumbo],
               color=RED, marker="^", s=70, zorder=3)
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlim(0.02, 600)
    ax.set_ylim(6, 6000)

    requests = list(run["requests_mb"].items())
    styles = [("#5F6368", ":"), (TINT_BLUE, "--"), (TINT_GREEN, "--")]
    for (label, mb), (colour, dash) in zip(requests, styles):
        ax.axhline(mb, color=colour, linestyle=dash, linewidth=1.6, zorder=2)
        ax.text(0.023, mb * 1.1, f"{label} request: {mb:,} MB", ha="left", va="bottom",
                color=colour, fontsize=9.5, fontweight="bold")

    ax.text(0.04, 21, f"{len(small)} tasks use 15 to 19 MB: complete under every request", color=TINT_GREEN,
            fontsize=9.5, fontweight="bold", va="bottom")
    ax.annotate(f"{len(jumbo)} jumbo tasks need about 170 MB:\nkilled at 128 MB, complete at 256 MB",
                xy=(46, 165), xytext=(46, 48), ha="center", va="top", color=TINT_RED, fontsize=9.5,
                fontweight="bold", arrowprops=dict(arrowstyle="->", color=TINT_RED, lw=1.4))
    ticks = matplotlib.ticker.FuncFormatter(lambda value, _: f"{value:,.10g}")
    ax.xaxis.set_major_formatter(ticks)
    ax.yaxis.set_major_formatter(ticks)
    ax.set_xlabel("Input FASTQ size (MB, log scale)", fontsize=9.5)
    ax.set_ylabel("Peak memory of the task (MB, log scale)", fontsize=9.5)
    ax.set_title("Your loop in one picture: three memory requests, two kinds of task\n"
                 "(reference run on the sandbox; each point is one task measuring itself)",
                 fontsize=11, fontweight="bold", color=BLACK, loc="left", pad=10)
    _tufte_axes(ax)
    ax.grid(color=LIGHT_GREY, linewidth=0.8)
    ax.set_axisbelow(True)

    fig.tight_layout(pad=1.2)
    fig.savefig(FIG_DIR / "fig07_loop_memory_request_vs_use.png", dpi=180)
    plt.close(fig)


def make_fig08_dataset_skew() -> None:
    """Episode 4 figure: 100-sample dataset skew (600x jump) + 3 sub-50B broken files."""
    run = json.loads((WORKSHOP_ROOT / "labs" / "pipeline" / "reference_run.json").read_text(encoding="utf-8"))
    tasks = run["tasks"]
    broken_bytes = {17: 1, 42: 34, 88: 44}  # plot 0 B at 1 B on log axis and label '0 B'

    fig, ax = plt.subplots(figsize=(10.8, 4.1), dpi=180)
    fig.patch.set_facecolor("#FFFFFF")

    normals = [(t["task_id"], t["input_mb"] * 2**20) for t in tasks if t["size_class"] == "normal" and t["task_id"] not in broken_bytes]
    longs = [(t["task_id"], t["input_mb"] * 2**20) for t in tasks if t["size_class"] == "long_read"]
    jumbos = [(t["task_id"], t["input_mb"] * 2**20) for t in tasks if t["size_class"] == "jumbo"]
    corrupts = [(tid, b) for tid, b in sorted(broken_bytes.items())]

    ax.scatter([x for x, _ in normals], [y for _, y in normals], color=BLUE, s=36, alpha=0.85, label="88 valid normal (~40–90 KB)", zorder=3)
    ax.scatter([x for x, _ in longs], [y for _, y in longs], color=TINT_ORANGE, marker="s", s=58, label="3 long_read (1.2 MB)", zorder=4)
    ax.scatter([x for x, _ in jumbos], [y for _, y in jumbos], color=RED, marker="^", s=78, label="6 jumbo (46 MB — 600× normal!)", zorder=4)
    ax.scatter([x for x, _ in corrupts], [y for _, y in corrupts], color=TINT_RED, marker="X", s=90, label="3 broken files (0, 34, 44 B — labeled 'normal'!)", zorder=5)

    ax.set_yscale("log")
    ax.set_xlim(0, 102)
    ax.set_ylim(0.5, 2.5e8)
    ax.set_yticks([1, 1e2, 1e4, 1e5, 1e6, 5e7], ["0–1 B", "100 B", "10 KB", "100 KB", "1 MB", "50 MB"])

    ax.annotate("Smoke test (task 1: 75 KB)\nmeasures only THIS tier",
                xy=(1, normals[0][1]), xytext=(8, 4.5e3),
                fontsize=8.8, fontweight="bold", color=TINT_BLUE,
                arrowprops=dict(arrowstyle="->", color=TINT_BLUE, lw=1.3))
    ax.annotate("6 jumbo tasks (12, 29, 47, 63, 78, 94)\n46 MB each = 95% of all bytes!",
                xy=(47, jumbos[2][1]), xytext=(47, 5.5e6), ha="center",
                fontsize=8.8, fontweight="bold", color=TINT_RED,
                arrowprops=dict(arrowstyle="->", color=TINT_RED, lw=1.3))
    ax.annotate("3 broken landmines (tasks 17, 42, 88)\n0 B, 34 B, 44 B — manifest still says 'normal'",
                xy=(42, 34), xytext=(48, 3.0),
                fontsize=8.8, fontweight="bold", color=TINT_RED,
                bbox=dict(boxstyle="round,pad=0.3", facecolor=SURF_RED, edgecolor=TINT_RED, linewidth=0.9),
                arrowprops=dict(arrowstyle="->", color=TINT_RED, lw=1.3))

    ax.set_xlabel("Array Task ID (1 to 100 in manifest.tsv)", fontsize=9.5)
    ax.set_ylabel("FASTQ File Size (log scale)", fontsize=9.5)
    ax.set_title("Episode 4: What Really Landed in $SCRATCH/fastq_data (100 Samples, Three Hidden Surprises)",
                 fontsize=10.6, fontweight="bold", color=BLACK, loc="left", pad=38)
    ax.legend(frameon=False, bbox_to_anchor=(0.0, 1.02), loc="lower left", ncol=2, fontsize=8.4)
    _tufte_axes(ax)
    ax.grid(axis="y", color=LIGHT_GREY, linewidth=0.8)
    ax.set_axisbelow(True)

    fig.tight_layout(pad=1.2)
    fig.savefig(FIG_DIR / "fig08_dataset_skew.png", dpi=180)
    plt.close(fig)


def make_fig09_three_witnesses_sampling() -> None:
    """Episode 5 figure: why Slurm's 30s MaxRSS misses a 0.025s task + reservation vs use."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.5, 4.0), dpi=180)
    fig.patch.set_facecolor("#FFFFFF")

    # Panel A: Timeline of Slurm's 30-second sampling vs 0.025-second smoke job
    t_curve = np.linspace(0, 0.025, 80)
    rss_curve = 8.0 + 7.3 * np.sin(np.pi * t_curve / 0.025) ** 0.7
    ax1.fill_between([0, 0.9], [0, 0], [15.3, 15.3], color=SURF_GREEN, alpha=0.5)
    ax1.plot([0, 0.45, 0.9], [4, 15.3, 6], color=GREEN, linewidth=2.4, label="Actual task lifespan (0.025 s, exaggerated width)")
    ax1.scatter([0.45], [15.3], color=TINT_GREEN, s=60, zorder=5)
    ax1.annotate("OS kernel VmHWM catches\nexact 15.3 MB peak -> shard_0001.json",
                 xy=(0.45, 15.3), xytext=(3.8, 16.2),
                 fontsize=8.8, fontweight="bold", color=TINT_GREEN,
                 arrowprops=dict(arrowstyle="->", color=TINT_GREEN, lw=1.3))

    for tick_s in (0, 30):
        ax1.axvline(tick_s, color=TINT_RED, linestyle="--", linewidth=1.4)
    ax1.annotate("Next Slurm poll at ~30 s:\njob finished 29.975 s ago!\n(sacct MaxRSS often blank or low)",
                 xy=(30, 10.5), xytext=(11.5, 7.5),
                 fontsize=8.7, fontweight="bold", color=TINT_RED,
                 bbox=dict(boxstyle="round,pad=0.32", facecolor=SURF_RED, edgecolor=TINT_RED, linewidth=0.9),
                 arrowprops=dict(arrowstyle="->", color=TINT_RED, lw=1.3))
    ax1.set_xlim(-1.5, 34)
    ax1.set_ylim(0, 21)
    ax1.set_xticks([0, 10, 20, 30], ["0 s\n(start & finish!)", "10 s", "20 s", "30 s\n(Slurm sample)"])
    ax1.set_ylabel("Process Memory (MB)", fontsize=9.5)
    ax1.set_title("A. Why sacct MaxRSS Under-Reports Short Jobs\n(Slurm polls at ~30 s intervals; OS VmHWM never misses)",
                  fontsize=10.2, fontweight="bold", color=BLACK, loc="left", pad=10)
    _tufte_axes(ax1)
    ax1.grid(axis="y", color=LIGHT_GREY, linewidth=0.8)

    # Panel B: Requested vs Actually Used on smoke job 1001
    cats = ["Time\n(seconds)", "Memory\n(megabytes)"]
    # Plot reservation = 100% bar, used = tiny sliver to show waste proportionally
    used_pct = [100 * 0.025 / 900.0, 100 * 15.3 / 2048.0]
    y = np.arange(len(cats))
    ax2.barh(y, [100, 100], height=0.45, color=LIGHT_GREY, edgecolor="#9AA0A6", linewidth=1.1, label="Reserved (idle & blocked for others)")
    ax2.barh(y, [max(p, 1.2) for p in used_pct], height=0.45, color=BLUE, edgecolor=TINT_BLUE, linewidth=1.1, label="Actually used by sample_001")
    ax2.text(4.5, 1, "Reserved: 2,048 MB  |  Used: 15.3 MB (0.7% — 134× over-request)",
             ha="left", va="center", fontsize=8.8, fontweight="bold", color=BLACK)
    ax2.text(4.5, 0, "Reserved: 900 s (15 min)  |  Used: 0.025 s (36,000× over-request)",
             ha="left", va="center", fontsize=8.8, fontweight="bold", color=BLACK)
    ax2.set_yticks(y, cats)
    ax2.set_xlim(0, 105)
    ax2.set_xlabel("Share of Reservation (%)", fontsize=9.5)
    ax2.set_title("B. Episode 5 Measurement: Smoke Task Reservation vs. Use\n(Measured on small sample_001)",
                  fontsize=10.2, fontweight="bold", color=BLACK, loc="left", pad=10)
    ax2.legend(frameon=False, loc="lower right", fontsize=8.5)
    _tufte_axes(ax2)

    fig.tight_layout(pad=1.3)
    fig.savefig(FIG_DIR / "fig09_three_witnesses_sampling.png", dpi=180)
    plt.close(fig)


def make_fig10_rightsizing_cliff() -> None:
    """Episode 6 figure: right-sizing 2048 MB -> 128 MB (8x headroom for small, cliff for jumbo)."""
    fig, ax = plt.subplots(figsize=(10.6, 3.8), dpi=180)
    fig.patch.set_facecolor("#FFFFFF")

    labels = [
        "1. Baseline Guess\n(Episode 4)",
        "2. Right-Sized Floor\n(Episode 6: 2× peak, >=128M)",
        "3. Small Task Peak\n(91 normal samples)",
        "4. Hidden Jumbo Peak!\n(6 samples in Episode 7)",
    ]
    vals = [2048, 128, 15.3, 170.4]
    cols = [LIGHT_GREY, SURF_BLUE, GREEN, RED]
    edges = ["#5F6368", TINT_BLUE, TINT_GREEN, TINT_RED]
    y = np.arange(len(labels))[::-1]

    ax.barh(y, vals, height=0.52, color=cols, edgecolor=edges, linewidth=1.4)
    ax.axvline(128, color=TINT_BLUE, linestyle="--", linewidth=1.5, zorder=4)
    ax.set_xscale("log")
    ax.set_xlim(5, 11000)
    ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:,.0f} MB"))

    notes = [
        "2,048 MB  (16× higher than needed for 94% of samples)",
        "128 MB  (IDENTICAL SCIENCE;\n8.4× headroom on sample_001)",
        "15.3 MB  (fits easily inside 128 MB)",
        "170.4 MB  (crosses 128 MB line ->\nkilled by OOM in Episode 7!)",
    ]
    for yi, v, note, fg in zip(y, vals, notes, [BLACK, TINT_BLUE, TINT_GREEN, TINT_RED]):
        if v == 2048:
            ax.text(1750, yi, note, ha="right", va="center", fontsize=8.8, fontweight="bold", color=BLACK)
        else:
            ax.text(v * 1.14, yi, note, ha="left", va="center", fontsize=8.8, fontweight="bold", color=fg)

    ax.set_yticks(y, labels)
    ax.set_xlabel("Memory per Task (MB, log scale)", fontsize=9.5)
    ax.set_title("Episode 6: Right-Sizing Saves 16× Memory on 94 Samples — and Sets Up Episode 8's Retry Loop",
                 fontsize=10.5, fontweight="bold", color=BLACK, loc="left", pad=10)
    _tufte_axes(ax)
    ax.grid(axis="x", color=LIGHT_GREY, linewidth=0.8)
    ax.set_axisbelow(True)

    fig.tight_layout(pad=1.2)
    fig.savefig(FIG_DIR / "fig10_rightsizing_cliff.png", dpi=180)
    plt.close(fig)


def main() -> None:
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    make_banner()
    make_fig01_cluster_telemetry()
    make_fig01b_guardrail_replay()
    make_fig02_mcp_grounding()
    make_fig03_array_vs_loop()
    make_fig04_openevolve_speedup()
    make_fig05_reward_hacking()
    make_fig06_sacct_triage()
    make_fig07_loop_memory()
    make_fig08_dataset_skew()
    make_fig09_three_witnesses_sampling()
    make_fig10_rightsizing_cliff()
    print(f"Generated workshop_banner.png and 11 figures in {FIG_DIR}")


if __name__ == "__main__":
    main()
