"""Measure sequential order-ingest latency in two dispatch backlog scenarios.

Run from the backend directory:
    python -m benchmarks.benchmark_dispatch --sizes 100 1000 10000

This is an in-memory service benchmark, not a claim about full HTTP throughput.
"""

import argparse
import json
import math
import os
import platform
import statistics
import time

from models.schemas import Location, Order, Partner
from services.dispatch_service import DispatchService


def benchmark_once(size: int, scenario: str) -> dict:
    service = DispatchService()
    if scenario == "one saturated partner":
        service.add_partner(Partner(id="BENCH_PARTNER", location=Location(x=50, y=50)))
    orders = [
        Order(
            id=f"BENCH_{index:05d}",
            location=(Location(x=50, y=50) if scenario == "one saturated partner" else
                      Location(x=float(index % 100), y=float((index * 37) % 100))),
            priority=(1 if scenario == "one saturated partner" else
                      (10 if index % 100 == 0 else 1)),
        )
        for index in range(size)
    ]

    samples_ms = []
    started = time.perf_counter()
    for order in orders:
        item_started = time.perf_counter()
        service.place_order(order)
        samples_ms.append((time.perf_counter() - item_started) * 1000)
    elapsed = time.perf_counter() - started

    sorted_samples = sorted(samples_ms)
    p95_index = max(0, math.ceil(0.95 * len(sorted_samples)) - 1)
    return {
        "total_seconds": elapsed,
        "mean_service_ms": statistics.mean(samples_ms),
        "p95_service_ms": sorted_samples[p95_index],
        "pending": sum(order.status.value == "PENDING" for order in service.orders.values()),
        "assigned": sum(order.status.value == "ASSIGNED" for order in service.orders.values()),
    }


def benchmark(size: int, runs: int, scenario: str) -> dict:
    trials = [benchmark_once(size, scenario) for _ in range(runs)]
    median_seconds = statistics.median(trial["total_seconds"] for trial in trials)
    return {
        "orders": size,
        "partners": 1 if scenario == "one saturated partner" else 0,
        "pending_after_run": trials[0]["pending"],
        "assigned_after_run": trials[0]["assigned"],
        "scenario": scenario,
        "runs": runs,
        "median_total_seconds": round(median_seconds, 6),
        "median_orders_per_second": round(size / median_seconds, 2),
        "median_mean_service_ms": round(
            statistics.median(trial["mean_service_ms"] for trial in trials), 6
        ),
        "median_p95_service_ms": round(
            statistics.median(trial["p95_service_ms"] for trial in trials), 6
        ),
        "trial_seconds": [round(trial["total_seconds"], 6) for trial in trials],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sizes", type=int, nargs="+", default=[100, 1000, 10000])
    parser.add_argument("--runs", type=int, default=5)
    args = parser.parse_args()

    print(
        json.dumps(
            {
                "environment": {
                    "python": platform.python_version(),
                    "platform": platform.platform(),
                    "processor": platform.processor() or "not reported",
                    "logical_cpu_count": os.cpu_count(),
                    "scenarios": ["no available partners", "one saturated partner"],
                },
                "runs_per_size": args.runs,
                "results": [
                    benchmark(size, args.runs, scenario)
                    for scenario in ("no available partners", "one saturated partner")
                    for size in args.sizes
                ],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
