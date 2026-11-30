"""OpenEvolve & standalone CLI evaluator for k-mer counting speedups (bonus B1)."""

from __future__ import annotations

import importlib.util
import sys
import time
import tracemalloc
from pathlib import Path

from openevolve.evaluation_result import EvaluationResult

LAB4_DIR = Path(__file__).resolve().parent
if str(LAB4_DIR) not in sys.path:
    sys.path.insert(0, str(LAB4_DIR))

from initial_program import (  # noqa: E402
    count_kmers as _baseline_count_kmers,
    generate_benchmark_sequences,
    reference_count_kmers,
)

_BENCH_SEQS = generate_benchmark_sequences(n_reads=1500, read_len=140, seed=42)
_ORACLE = reference_count_kmers(_BENCH_SEQS, k=6)


def _measure_baseline_ms() -> float:
    t0 = time.perf_counter()
    _ = _baseline_count_kmers(_BENCH_SEQS, 6)
    return max((time.perf_counter() - t0) * 1000.0, 1.0)


_BASELINE_MS = _measure_baseline_ms()


def _load_module(program_path: str):
    spec = importlib.util.spec_from_file_location("candidate_kmer", program_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load {program_path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def evaluate(program_path: str) -> EvaluationResult:
    """Verify exact k-mer counts and score median runtime speedup."""
    try:
        mod = _load_module(program_path)
        fn = getattr(mod, "count_kmers")
        candidate_out = fn(_BENCH_SEQS, 6)
    except Exception as exc:
        return EvaluationResult(
            metrics={"combined_score": 0.0, "correct": 0.0},
            artifacts={"error": f"Execution failed: {exc}"},
        )

    if candidate_out != _ORACLE:
        return EvaluationResult(
            metrics={"combined_score": 0.0, "correct": 0.0},
            artifacts={
                "error": "Exact k-mer count mismatch against reference oracle.",
                "expected_unique": str(len(_ORACLE)),
                "got_unique": str(len(candidate_out) if isinstance(candidate_out, dict) else "invalid"),
            },
        )

    timings_ms: list[float] = []
    for _ in range(3):
        t0 = time.perf_counter()
        _ = fn(_BENCH_SEQS, 6)
        timings_ms.append((time.perf_counter() - t0) * 1000.0)
    median_ms = sorted(timings_ms)[1]

    tracemalloc.start()
    _ = fn(_BENCH_SEQS, 6)
    _, peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    speedup = _BASELINE_MS / max(median_ms, 0.05)
    combined = float(speedup / (1.0 + speedup))

    return EvaluationResult(
        metrics={
            "combined_score": round(combined, 4),
            "correct": 1.0,
            "runtime_ms": round(median_ms, 3),
            "speedup_x": round(speedup, 2),
            "peak_mem_mb": round(peak_bytes / (1024 * 1024), 2),
        },
        artifacts={
            "runtime_summary": f"median={median_ms:.2f} ms (speedup={speedup:.2f}x vs {round(_BASELINE_MS, 1)} ms baseline)",
            "memory_summary": f"peak_traced={peak_bytes / (1024 * 1024):.2f} MB",
        },
    )


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python evaluator.py <candidate_program.py>")
        sys.exit(1)
    res = evaluate(sys.argv[1])
    print("Metrics:", res.metrics)
    print("Artifacts:", res.artifacts)
