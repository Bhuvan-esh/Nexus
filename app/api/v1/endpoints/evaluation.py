import os
import json
from fastapi import APIRouter
from eval.benchmark import run_benchmark, WORKSPACE_ROOT

router = APIRouter(prefix="/evaluation", tags=["Evaluation & Benchmarks"])

@router.get("/metrics")
async def get_benchmark_metrics():
    """Returns the latest benchmark evaluation metrics across CER, WER, Accuracy, and Latency."""
    report_file = os.path.join(WORKSPACE_ROOT, "eval", "results", "benchmark_report.json")
    if os.path.exists(report_file):
        try:
            with open(report_file, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass

    return run_benchmark()

@router.post("/run")
async def trigger_benchmark_run():
    """Triggers an empirical benchmark evaluation run against the test dataset."""
    return run_benchmark()
