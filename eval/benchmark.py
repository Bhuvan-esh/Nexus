import os
import sys
import json
import time
from typing import List, Dict, Any, Tuple

# Ensure workspace root is in sys.path
WORKSPACE_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if WORKSPACE_ROOT not in sys.path:
    sys.path.insert(0, WORKSPACE_ROOT)

from app.pipeline.orchestrator import orchestrator
from app.pipeline.preprocessor.normalizer import KannadaNormalizer

def levenshtein_distance(s1: str, s2: str) -> int:
    """Computes exact edit distance between two strings."""
    if len(s1) < len(s2):
        return levenshtein_distance(s2, s1)
    if len(s2) == 0:
        return len(s1)

    previous_row = list(range(len(s2) + 1))
    for i, c1 in enumerate(s1):
        current_row = [i + 1]
        for j, c2 in enumerate(s2):
            insertions = previous_row[j + 1] + 1
            deletions = current_row[j] + 1
            substitutions = previous_row[j] + (c1 != c2)
            current_row.append(min(insertions, deletions, substitutions))
        previous_row = current_row
    return previous_row[-1]

def calculate_cer(predicted: str, target: str) -> float:
    """Computes Character Error Rate (CER) normalized by target length."""
    t_norm = KannadaNormalizer.normalize(target.strip())
    p_norm = KannadaNormalizer.normalize(predicted.strip())
    if not t_norm:
        return 0.0 if not p_norm else 1.0
    dist = levenshtein_distance(p_norm, t_norm)
    return dist / len(t_norm)

def calculate_wer(predicted: str, target: str) -> float:
    """Computes Word Error Rate (WER)."""
    t_words = target.strip().split()
    p_words = predicted.strip().split()
    if not t_words:
        return 0.0 if not p_words else 1.0

    # Word-level edit distance
    n = len(t_words)
    m = len(p_words)
    dp = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n + 1):
        dp[i][0] = i
    for j in range(m + 1):
        dp[0][j] = j

    for i in range(1, n + 1):
        for j in range(1, m + 1):
            cost = 0 if t_words[i - 1] == p_words[j - 1] else 1
            dp[i][j] = min(dp[i - 1][j] + 1, dp[i][j - 1] + 1, dp[i - 1][j - 1] + cost)

    return dp[n][m] / len(t_words)

def run_benchmark(dataset_path: str = None) -> Dict[str, Any]:
    """Runs transliteration benchmark over the labeled test set."""
    if not dataset_path:
        dataset_path = os.path.join(WORKSPACE_ROOT, "eval", "data", "kannada_benchmark.json")

    with open(dataset_path, "r", encoding="utf-8") as f:
        samples = json.load(f)

    total_samples = len(samples)
    top1_correct = 0
    top3_correct = 0
    total_cer = 0.0
    total_wer = 0.0
    latencies = []

    category_stats: Dict[str, Dict[str, Any]] = {}
    detailed_results = []

    for item in samples:
        input_text = item["input"]
        target = item["target"]
        category = item.get("category", "General")

        if category not in category_stats:
            category_stats[category] = {
                "total": 0,
                "top1_matches": 0,
                "cer_sum": 0.0,
                "wer_sum": 0.0
            }

        t0 = time.perf_counter()
        resp = orchestrator.process(input_text)
        lat_ms = (time.perf_counter() - t0) * 1000
        latencies.append(lat_ms)

        pred = resp.primary_output
        alts = [a.text for a in resp.alternatives] if hasattr(resp, "alternatives") else []
        candidates = [pred] + alts

        cer = calculate_cer(pred, target)
        wer = calculate_wer(pred, target)
        is_top1 = KannadaNormalizer.normalize(pred) == KannadaNormalizer.normalize(target)
        is_top3 = any(KannadaNormalizer.normalize(c) == KannadaNormalizer.normalize(target) for c in candidates[:3])

        if is_top1:
            top1_correct += 1
        if is_top3:
            top3_correct += 1

        total_cer += cer
        total_wer += wer

        category_stats[category]["total"] += 1
        if is_top1:
            category_stats[category]["top1_matches"] += 1
        category_stats[category]["cer_sum"] += cer
        category_stats[category]["wer_sum"] += wer

        detailed_results.append({
            "input": input_text,
            "target": target,
            "prediction": pred,
            "category": category,
            "cer": round(cer, 4),
            "top1_match": is_top1,
            "top3_match": is_top3,
            "latency_ms": round(lat_ms, 2)
        })

    latencies.sort()
    p50 = latencies[len(latencies) // 2]
    p90 = latencies[int(len(latencies) * 0.90)]
    p95 = latencies[int(len(latencies) * 0.95)]

    avg_cer = (total_cer / total_samples) * 100
    avg_wer = (total_wer / total_samples) * 100
    top1_acc = (top1_correct / total_samples) * 100
    top3_acc = (top3_correct / total_samples) * 100

    cat_breakdown = {}
    for cat, stats in category_stats.items():
        tot = stats["total"]
        cat_breakdown[cat] = {
            "samples": tot,
            "exact_match_pct": round((stats["top1_matches"] / tot) * 100, 1),
            "cer_pct": round((stats["cer_sum"] / tot) * 100, 1),
            "status": "PASS" if (stats["top1_matches"] / tot) >= 0.85 else "WARN"
        }

    report = {
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "total_samples": total_samples,
        "metrics": {
            "character_error_rate_pct": round(avg_cer, 2),
            "word_error_rate_pct": round(avg_wer, 2),
            "exact_match_top1_pct": round(top1_acc, 2),
            "candidate_hit_top3_pct": round(top3_acc, 2),
            "latency_p50_ms": round(p50, 2),
            "latency_p90_ms": round(p90, 2),
            "latency_p95_ms": round(p95, 2),
        },
        "category_breakdown": cat_breakdown,
        "detailed_results": detailed_results
    }

    # Save to eval/results/benchmark_report.json
    results_dir = os.path.join(WORKSPACE_ROOT, "eval", "results")
    os.makedirs(results_dir, exist_ok=True)
    report_file = os.path.join(results_dir, "benchmark_report.json")
    with open(report_file, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)

    return report

def print_report(report: Dict[str, Any]):
    m = report["metrics"]
    print("=" * 65)
    print("           NEXUS KANNADA TRANSLITERATION BENCHMARK REPORT")
    print("=" * 65)
    print(f"Total Evaluated Samples : {report['total_samples']}")
    print(f"Exact Match Accuracy (Top-1) : {m['exact_match_top1_pct']}% (Target: > 90.0%)")
    print(f"Top-3 Candidate Accuracy     : {m['candidate_hit_top3_pct']}%")
    print(f"Character Error Rate (CER)   : {m['character_error_rate_pct']}% (Target: < 5.0%)")
    print(f"Word Error Rate (WER)        : {m['word_error_rate_pct']}% (Target: < 8.0%)")
    print(f"Median Latency (p50)         : {m['latency_p50_ms']} ms")
    print(f"95th Percentile Latency (p95): {m['latency_p95_ms']} ms")
    print("-" * 65)
    print("Category Breakdown:")
    print(f"{'Category':<28} | {'Samples':<7} | {'Exact Match':<11} | {'CER':<7} | {'Status'}")
    print("-" * 65)
    for cat, stats in report["category_breakdown"].items():
        print(f"{cat:<28} | {stats['samples']:<7} | {stats['exact_match_pct']:<10}% | {stats['cer_pct']:<6}% | {stats['status']}")
    print("=" * 65)

if __name__ == "__main__":
    report = run_benchmark()
    print_report(report)
