from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rankgate.workbench import Workbench


def config_record(required=10):
    return {
        "experiment": "rank-exp",
        "baseline_model": "v17",
        "candidate_model": "v18",
        "cohorts": {"east": required, "west": required},
        "min_lift_bps": 50,
    }


def rows(start, count, delta_bps=100):
    return [
        {"impression": start + index, "delta_bps": delta_bps}
        for index in range(count)
    ]


def receipt(cohort, model="v18", generation=2, shard="shard-a",
            start=0, count=5, delta_bps=100, chunks=None):
    return {
        "experiment": "rank-exp",
        "cohort": cohort,
        "shard": shard,
        "model": model,
        "generation": generation,
        "chunks": chunks if chunks is not None else [
            rows(start, count, delta_bps)],
    }


class WorkbenchTest(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "rankgate.db"
        self.work = Workbench(self.path)

    def send(self, action, **data):
        value = self.work.execute(action, data)
        return value.get("result", value) if isinstance(value, dict) else value

    def baseline(self):
        self.send("configure", config=config_record())
        for cohort, start in (("east", 0), ("west", 10000)):
            for index in range(2):
                self.send("upload", receipt=receipt(
                    cohort, "v17", 1, f"shard-{index}",
                    start + index * 5, 5, 0))
        snapshot = self.send("snapshot", model="v17", evidence_generation=1)
        release = self.send(
            "release", request="baseline", snapshot=snapshot["digest"])
        return snapshot, release

    def candidate(self):
        self.baseline()
        for index in range(2):
            self.send("upload", receipt=receipt(
                "east", "v18", 2, f"shard-{index}", index * 5, 5, 100))
        self.send("upload", receipt=receipt(
            "west", "v18", 2, "shard-0", 10000, 4, 80))
        return self.send("snapshot", model="v18", evidence_generation=2)


class CanaryTest(WorkbenchTest):
    """Baseline plus a candidate with complete east and partial west.

    ``REQUIRED`` mirrors the production scenario in miniature: west arrives
    with ``WEST_PARTIAL`` of the exposure it needs.
    """

    REQUIRED = 1000
    WEST_PARTIAL = 400

    def scaled_baseline(self):
        half = self.REQUIRED // 2
        self.send("configure", config=config_record(self.REQUIRED))
        for cohort, base in (("east", 0), ("west", 100000)):
            for index in range(2):
                self.send("upload", receipt=receipt(
                    cohort, "v17", 1, f"shard-{index}",
                    base + index * half, half, 0))
        snapshot = self.send("snapshot", model="v17", evidence_generation=1)
        release = self.send(
            "release", request="baseline-v17", snapshot=snapshot["digest"])
        return snapshot, release

    def partial_candidate(self):
        half = self.REQUIRED // 2
        for index in range(2):
            self.send("upload", receipt=receipt(
                "east", "v18", 2, f"shard-{index}",
                index * half, half, 100))
        self.send("upload", receipt=receipt(
            "west", "v18", 2, "shard-0", 100000, self.WEST_PARTIAL, 80))
        return self.send("snapshot", model="v18", evidence_generation=2)

    def complete_west(self):
        self.send("upload", receipt=receipt(
            "west", "v18", 2, "shard-1", 100000 + self.WEST_PARTIAL,
            self.REQUIRED - self.WEST_PARTIAL, 80))
        return self.send("snapshot", model="v18", evidence_generation=2)
