"""Benchmark successful sequential dispatch with a fleet sized for the load.

Run from backend/:
    python -m benchmarks.benchmark_successful_dispatch --sizes 100 1000 10000

This measures order ID generation, Pydantic model creation, and the in-memory
dispatch service. HTTP serialization and network latency are excluded.
"""

import argparse
import json
import math
import platform
import random
import statistics
import time

from main import new_order_id
from models.schemas import Location, Order, Partner
from services.dispatch_service import DispatchService


def percentile(samples: list[float], value: float) -> float:
    ordered = sorted(samples)
    index = max(0, math.ceil(value * len(ordered)) - 1)
    return ordered[index]


def run_once(order_count: int, seed: int) -> dict:
    rng = random.Random(seed)
    service = DispatchService()
    partner_count = order_count
    locations = [Location(x=rng.uniform(0, 100), y=rng.uniform(0, 100))
                 for _ in range(partner_count)]

    setup_started = time.perf_counter()
    for location in locations:
        service.add_partner(Partner(id=new_order_id(), location=location))
    setup_seconds = time.perf_counter() - setup_started

    request_latencies_ms = []
    started = time.perf_counter()
    for index in range(order_count):
        location = locations[index]
        request_started = time.perf_counter()
        order = Order(
            id=new_order_id(),
            location=location,
            priority=10 if index % 100 == 0 else 1,
        )
        service.place_order(order)
        request_latencies_ms.append((time.perf_counter() - request_started) * 1000)
    dispatch_seconds = time.perf_counter() - started

    assigned = sum(order.status.value == "ASSIGNED" for order in service.orders.values())
    pending = sum(order.status.value == "PENDING" for order in service.orders.values())
    unique_ids = len({order.id for order in service.orders.values()})
    return {
        "orders": order_count,
        "partners": partner_count,
        "assigned": assigned,
        "pending": pending,
        "unique_order_ids": unique_ids,
        "partner_setup_seconds": setup_seconds,
        "dispatch_seconds": dispatch_seconds,
        "orders_per_second": order_count / dispatch_seconds,
        "mean_latency_ms": statistics.mean(request_latencies_ms),
        "p50_latency_ms": percentile(request_latencies_ms, 0.50),
        "p95_latency_ms": percentile(request_latencies_ms, 0.95),
        "p99_latency_ms": percentile(request_latencies_ms, 0.99),
    }


def summarize(order_count: int, runs: int) -> dict:
    trials = [run_once(order_count, seed=20261211 + run) for run in range(runs)]
    summary = {
        "orders": order_count,
        "partners": order_count,
        "assigned": min(trial["assigned"] for trial in trials),
        "pending": max(trial["pending"] for trial in trials),
        "unique_order_ids": min(trial["unique_order_ids"] for trial in trials),
        "runs": runs,
    }
    for key in (
        "partner_setup_seconds",
        "dispatch_seconds",
        "orders_per_second",
        "mean_latency_ms",
        "p50_latency_ms",
        "p95_latency_ms",
        "p99_latency_ms",
    ):
        summary[key] = round(statistics.median(trial[key] for trial in trials), 6)
    summary["trial_dispatch_seconds"] = [round(trial["dispatch_seconds"], 6) for trial in trials]
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sizes", type=int, nargs="+", default=[100, 1000, 10000])
    parser.add_argument("--runs", type=int, default=3)
    args = parser.parse_args()
    print(json.dumps({
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "processor": platform.processor() or "not reported",
        },
        "method": "sequential service dispatch; one available partner per order",
        "runs_per_size": args.runs,
        "results": [summarize(size, args.runs) for size in args.sizes],
    }, indent=2))


if __name__ == "__main__":
    main()
