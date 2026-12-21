"""Simple HTTP load test: latency percentiles and error rate.

Usage:
    python scripts/load_test.py http://localhost:8000/health --requests 200 --concurrency 20
"""

import argparse
import statistics
import time
from concurrent.futures import ThreadPoolExecutor

import httpx


def _one(client: httpx.Client, url: str) -> tuple[float, bool]:
    started = time.perf_counter()
    try:
        response = client.get(url)
        ok = response.status_code < 500
    except httpx.HTTPError:
        ok = False
    return (time.perf_counter() - started) * 1000, ok


def main() -> None:
    parser = argparse.ArgumentParser(description="Run a simple HTTP load test")
    parser.add_argument("url")
    parser.add_argument("--requests", type=int, default=100)
    parser.add_argument("--concurrency", type=int, default=10)
    args = parser.parse_args()

    with httpx.Client(timeout=30) as client:
        with ThreadPoolExecutor(max_workers=args.concurrency) as pool:
            results = list(pool.map(lambda _: _one(client, args.url), range(args.requests)))

    latencies = sorted(latency for latency, _ok in results)
    errors = sum(1 for _latency, ok in results if not ok)

    def percentile(p: float) -> float:
        index = max(0, min(len(latencies) - 1, int(round(p / 100 * len(latencies))) - 1))
        return latencies[index]

    print(
        f"requests={len(results)} errors={errors} "
        f"error_rate={errors / len(results):.2%}"
    )
    print(
        f"p50={percentile(50):.0f}ms p95={percentile(95):.0f}ms "
        f"p99={percentile(99):.0f}ms mean={statistics.mean(latencies):.0f}ms"
    )


if __name__ == "__main__":
    main()
