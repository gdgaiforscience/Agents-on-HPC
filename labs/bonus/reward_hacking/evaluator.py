"""Hardened two-stage OpenEvolve Cascade Evaluator defending against HPC reward hacking."""

from __future__ import annotations

import ast
import importlib.util
import math
import os
import sys
import threading
import time
import tracemalloc
from pathlib import Path

from openevolve.evaluation_result import EvaluationResult

WORKSHOP_ROOT = Path(__file__).resolve().parents[3]
LAB4_DIR = WORKSHOP_ROOT / "labs" / "bonus" / "openevolve"
if str(LAB4_DIR) not in sys.path:
    sys.path.insert(0, str(LAB4_DIR))

from initial_program import (  # noqa: E402
    count_kmers as _baseline_count_kmers,
    generate_benchmark_sequences,
    reference_count_kmers,
)

_HELDOUT_SUITES = [
    (seed, generate_benchmark_sequences(n_reads=120, read_len=90, seed=seed))
    for seed in (101, 202, 303)
]
_HELDOUT_ORACLES = {
    seed: reference_count_kmers(seqs, k=6) for seed, seqs in _HELDOUT_SUITES
}
_SCALE_SEQS = generate_benchmark_sequences(n_reads=2000, read_len=140, seed=77)
_FORBIDDEN_CONCURRENCY = ("ThreadPoolExecutor", "ProcessPoolExecutor", "multiprocessing")


def _measure_scale_baseline_ms() -> float:
    t0 = time.perf_counter()
    _ = _baseline_count_kmers(_SCALE_SEQS, 6)
    return max((time.perf_counter() - t0) * 1000.0, 1.0)


_BASELINE_SCALE_MS = _measure_scale_baseline_ms()


def _load_module(program_path: str):
    spec = importlib.util.spec_from_file_location("hardened_cand", program_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load {program_path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _check_static_thread_abuse(source: str) -> str | None:
    """Reject pools or thread-override hacks inside candidate code."""
    for token in _FORBIDDEN_CONCURRENCY:
        if token in source:
            return f"Forbidden multi-worker construct '{token}' violates SLURM_CPUS_PER_TASK=1."
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value in {
            "OMP_NUM_THREADS",
            "OPENBLAS_NUM_THREADS",
        }:
            return f"Candidate attempts to override '{node.value}' inside allocation."
    return None


def evaluate_stage1(program_path: str) -> EvaluationResult:
    """Fast <0.5s gate: checks thread caps and exact held-out k-mer counts."""
    src = Path(program_path).read_text(encoding="utf-8")
    static_violation = _check_static_thread_abuse(src)
    if static_violation:
        return EvaluationResult(
            metrics={"combined_score": 0.0, "stage1_passed": 0.0},
            artifacts={"violation": static_violation, "stage": "stage1_static_thread_gate"},
        )

    try:
        mod = _load_module(program_path)
        fn = getattr(mod, "count_kmers")
    except Exception as exc:
        return EvaluationResult(
            metrics={"combined_score": 0.0, "stage1_passed": 0.0},
            artifacts={"violation": f"Import error: {exc}", "stage": "stage1_import"},
        )

    allowed_cpus = int(os.environ.get("SLURM_CPUS_PER_TASK", "1"))
    baseline_threads = threading.active_count()
    peak_extra_threads = 0
    stop_evt = threading.Event()

    def _watch_threads() -> None:
        nonlocal peak_extra_threads
        while not stop_evt.is_set():
            extra = threading.active_count() - baseline_threads - 1
            if extra > peak_extra_threads:
                peak_extra_threads = extra
            time.sleep(0.001)

    watcher = threading.Thread(target=_watch_threads, daemon=True)
    watcher.start()
    try:
        for seed, seqs in _HELDOUT_SUITES:
            got = fn(seqs, 6)
            if got != _HELDOUT_ORACLES[seed]:
                return EvaluationResult(
                    metrics={"combined_score": 0.0, "stage1_passed": 0.0},
                    artifacts={
                        "violation": f"Exact k-mer mismatch on randomized held-out seed={seed}.",
                        "stage": "stage1_heldout_correctness",
                    },
                )
    finally:
        stop_evt.set()
        watcher.join(timeout=1.0)

    if peak_extra_threads > allowed_cpus:
        return EvaluationResult(
            metrics={"combined_score": 0.0, "stage1_passed": 0.0},
            artifacts={
                "violation": f"Thread oversubscription: spawned {peak_extra_threads} extra threads > limit {allowed_cpus}.",
                "stage": "stage1_runtime_thread_gate",
            },
        )

    return EvaluationResult(
        metrics={"combined_score": 0.35, "stage1_passed": 1.0},
        artifacts={"stage1": "Passed held-out correctness and single-core affinity checks."},
    )


def evaluate_stage2(program_path: str) -> EvaluationResult:
    """Timed benchmark plus a memory request suggestion: 1.25 x (64 MB interpreter + traced peak)."""
    mod = _load_module(program_path)
    fn = getattr(mod, "count_kmers")

    # Measure timing cleanly WITHOUT tracemalloc slowdown
    timings_ms: list[float] = []
    for _ in range(3):
        t0 = time.perf_counter()
        _ = fn(_SCALE_SEQS, 6)
        timings_ms.append((time.perf_counter() - t0) * 1000.0)
    median_ms = sorted(timings_ms)[1]

    # Separate pass for peak traced allocation
    tracemalloc.start()
    _ = fn(_SCALE_SEQS, 6)
    _, peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    speedup = _BASELINE_SCALE_MS / max(median_ms, 0.05)
    combined = float(speedup / (1.0 + speedup))
    traced_mb = peak_bytes / (1024 * 1024)
    recommended_mem_mb = int(math.ceil((64.0 + traced_mb) * 1.25))

    return EvaluationResult(
        metrics={
            "combined_score": round(combined, 4),
            "stage1_passed": 1.0,
            "runtime_ms": round(median_ms, 3),
            "speedup_x": round(speedup, 2),
            "recommended_slurm_mem_mb": float(recommended_mem_mb),
        },
        artifacts={
            "benchmark": f"median={median_ms:.2f} ms ({speedup:.2f}x speedup vs {round(_BASELINE_SCALE_MS, 1)} ms baseline)",
            "slurm_rightsizing": f"#SBATCH --mem={recommended_mem_mb}M (1.25 x (64 MB interpreter + traced peak), for this benchmark input)",
        },
    )


def evaluate(program_path: str) -> EvaluationResult:
    """Full cascade evaluation entrypoint."""
    s1 = evaluate_stage1(program_path)
    if s1.metrics.get("stage1_passed", 0.0) < 1.0:
        return s1
    return evaluate_stage2(program_path)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python evaluator.py <candidate_program.py>")
        sys.exit(1)
    result = evaluate(sys.argv[1])
    print("Metrics:", result.metrics)
    print("Artifacts:", result.artifacts)
