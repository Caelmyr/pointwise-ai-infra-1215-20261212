"""Ranking release demos and stress probes."""

import random
from pathlib import Path
from statistics import quantiles
from tempfile import TemporaryDirectory
from time import perf_counter
import tracemalloc

from rankgate.intake.service import configure, receive
from rankgate.snapshot.service import build as build_snapshot
from rankgate.workbench import Workbench


def experiment_config(required=10000):
    return {
        "experiment": "rank-exp",
        "baseline_model": "v17",
        "candidate_model": "v18",
        "cohorts": {"east": required, "west": required},
        "min_lift_bps": 50,
    }


def rows(start, count, delta_bps):
    return [
        {"impression": start + index, "delta_bps": delta_bps}
        for index in range(count)
    ]


def receipt(cohort, model, generation, shard, start, count, delta_bps,
            chunks=None):
    return {
        "experiment": "rank-exp",
        "cohort": cohort,
        "shard": shard,
        "model": model,
        "generation": generation,
        "chunks": chunks if chunks is not None else [
            rows(start, count, delta_bps)],
    }


def demo(workbench):
    def send(action, **data):
        return workbench.execute(action, data)["result"]

    send("configure", config=experiment_config())
    for cohort, base in (("east", 0), ("west", 100000)):
        for index in range(2):
            send("upload", receipt=receipt(
                cohort, "v17", 1, f"shard-{index}",
                base + index * 5000, 5000, 0))
    baseline_snapshot = send(
        "snapshot", model="v17", evidence_generation=1)
    baseline_release = send(
        "release", request="baseline-v17",
        snapshot=baseline_snapshot["digest"])
    for index in range(2):
        send("upload", receipt=receipt(
            "east", "v18", 2, f"shard-{index}",
            index * 5000, 5000, 100))
    send("upload", receipt=receipt(
        "west", "v18", 2, "shard-0", 100000, 4000, 80))
    candidate = send("snapshot", model="v18", evidence_generation=2)
    canary = send("release", request="candidate-v18",
                  snapshot=candidate["digest"])
    hold_before = workbench.execute("hold", {})
    restarted = Workbench(workbench.ledger.storage.path)
    # Complete west evidence, then a full release replaces the canary.
    send("upload", receipt=receipt(
        "west", "v18", 2, "shard-1", 104000, 6000, 80))
    complete = send("snapshot", model="v18", evidence_generation=2)
    promoted = send("release", request="candidate-v18-complete",
                    snapshot=complete["digest"])
    hold_after = workbench.execute("hold", {})
    restart_full = Workbench(workbench.ledger.storage.path)
    return {
        "policy": canary["policy"]["policy"],
        "baseline_snapshot": baseline_snapshot,
        "baseline_release": baseline_release,
        "candidate_snapshot": candidate,
        "candidate_decision": canary["decision"],
        "canary_model_map": canary["credential"]["model_map"]["mapping"],
        "canary_evidence": canary["credential"]["evidence"],
        "hold_before": hold_before,
        "hold_after_promotion": hold_after,
        "restart_active": restarted.execute("active", {}),
        "east_route": restarted.execute("route", {"cohort": "east"}),
        "west_route": restarted.execute("route", {"cohort": "west"}),
        "promoted_decision": promoted["decision"],
        "promoted_model_map": promoted["credential"]["model_map"]["mapping"],
        "full_east_route": restart_full.execute("route", {"cohort": "east"}),
        "full_west_route": restart_full.execute("route", {"cohort": "west"}),
    }


def isolated_demo():
    with TemporaryDirectory() as directory:
        return demo(Workbench(Path(directory) / "rankgate.db"))


def chunk_rows(values, rng):
    stream = list(values)
    rng.shuffle(stream)
    chunks = []
    cursor = 0
    while cursor < len(stream):
        width = rng.randrange(1, 23)
        chunks.append(stream[cursor:cursor + width])
        cursor += width
    return chunks


def fuzz(size, rounds, seed):
    config = configure(experiment_config(size))
    rng = random.Random(seed)
    baseline = None
    for _ in range(rounds):
        receipts = [
            receive(receipt(
                "east", "v18", 2, "a", 0, size, 100,
                chunks=chunk_rows(rows(0, size, 100), rng)), config),
            receive(receipt(
                "west", "v18", 2, "a", 100000, size // 2, 80,
                chunks=chunk_rows(rows(100000, size // 2, 80), rng)), config),
        ]
        record = build_snapshot(config, receipts, "v18", 2)
        core = {
            "cohorts": record["cohorts"],
            "coverage": record["coverage"],
        }
        if baseline is None:
            baseline = core
        if core != baseline:
            raise ValueError("chunk grouping changed merged gain evidence")
    return {"trials": rounds, "size": size, "seed": seed,
            "east_gain_bps": baseline["cohorts"]["east"]["gain_bps"]}


def bench(size, repeats):
    config = configure(experiment_config(size))
    timings = []
    tracemalloc.start()
    try:
        for _ in range(repeats):
            started = perf_counter()
            receipts = [
                receive(receipt("east", "v18", 2, "a", 0, size, 100), config),
                receive(receipt("west", "v18", 2, "a", 100000, size, 80),
                        config),
            ]
            build_snapshot(config, receipts, "v18", 2)
            timings.append(perf_counter() - started)
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    return {
        "cohorts": 2,
        "impressions_per_cohort": size,
        "repeats": repeats,
        "merges_per_second": repeats / sum(timings),
        "p95_seconds": quantiles(timings, n=20, method="inclusive")[18],
        "peak_bytes": peak,
    }
