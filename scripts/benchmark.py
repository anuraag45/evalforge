import json
import platform
import time
from evalforge_api.metrics import score, aggregate


def benchmark():
    results = []
    for count in (100, 1000, 10000):
        samples = []
        started = time.perf_counter()
        for i in range(count):
            value, _ = score(
                "token_f1",
                {"reference_answer": "Refunds are available within thirty days"},
                {"content": "Refunds available within thirty days"},
            )
            samples.append(value)
        metric_seconds = time.perf_counter() - started
        started = time.perf_counter()
        agg = aggregate(samples)
        results.append(
            {
                "cases": count,
                "metric_seconds": metric_seconds,
                "cases_per_second": count / metric_seconds,
                "aggregation_seconds": time.perf_counter() - started,
                "mean": agg["mean"],
            }
        )
    print(
        json.dumps(
            {
                "environment": platform.platform(),
                "processor": platform.processor(),
                "benchmarks": results,
                "scope": "single process deterministic CPU benchmark; excludes network, database, workers and LLMs",
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    benchmark()
