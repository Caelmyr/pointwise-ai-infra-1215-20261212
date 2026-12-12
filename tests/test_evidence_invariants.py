import unittest
import random
from copy import deepcopy

from tests.kit import config_record, receipt, rows
from rankgate.intake.service import configure, receive
from rankgate.merge.service import merge
from rankgate.snapshot.service import build, compare
from rankgate.workbench import Workbench


def chunked(values, rng):
    stream = list(values)
    rng.shuffle(stream)
    chunks = []
    while stream:
        width = rng.randrange(1, 7)
        chunks.append(stream[:width])
        stream = stream[width:]
    return chunks


class TestMergeObligationA(unittest.TestCase):
    """Shard/chunk order and arrival must not change merged evidence."""

    def setUp(self):
        self.config = configure(config_record(10))

    def test_chunking_and_shard_splits_are_equivalent(self):
        rng = random.Random(7)
        values = rows(0, 10, 100)
        first = receive(receipt("east", chunks=[values]), self.config)
        second = receive(
            receipt("east", shard="b", chunks=chunked(values, rng)),
            self.config)
        third = receive(
            receipt("east", shard="c", chunks=chunked(values[::-1], rng)),
            self.config)
        merged = merge(self.config, [first, second, third], "v18", 2)
        self.assertEqual(merged["cohorts"]["east"], {
            "exposure": 10,
            "weighted_delta": 1000,
            "gain_bps": 100,
            "shards": ["b", "c", "shard-a"],
        })

    def test_partial_west_is_never_promoted_to_full_exposure(self):
        receipts = [
            receive(receipt("east", count=10), self.config),
            receive(receipt("west", start=1000, count=4, delta_bps=80),
                    self.config),
        ]
        record = build(self.config, receipts, "v18", 2)
        self.assertEqual(record["cohorts"]["west"]["exposure"], 4)
        self.assertEqual(record["cohorts"]["west"]["weighted_delta"], 320)
        self.assertFalse(record["coverage"]["cohorts"]["west"]["ready"])
        self.assertEqual(record["coverage"]["cohorts"]["west"]["missing"], 6)

    def test_snapshot_digest_is_order_invariant(self):
        receipts = [
            receive(receipt("east", count=5), self.config),
            receive(receipt("east", shard="b", start=5, count=5,
                            delta_bps=200), self.config),
            receive(receipt("west", start=1000, count=4), self.config),
        ]
        first = build(self.config, receipts, "v18", 2)
        second = build(self.config, list(reversed(receipts)), "v18", 2)
        self.assertEqual(first["digest"], second["digest"])
        self.assertEqual(compare(first, second)["sources"], {})

    def test_conflicting_impression_across_orderings_is_rejected(self):
        good = rows(0, 5, 100)
        bad = rows(0, 5, 101)
        first = receive(receipt("east", shard="a", chunks=[good]), self.config)
        second = receive(receipt("east", shard="b", chunks=[bad]), self.config)
        with self.assertRaisesRegex(ValueError, "conflicting"):
            merge(self.config, [first, second], "v18", 2)
        with self.assertRaisesRegex(ValueError, "conflicting"):
            merge(self.config, [second, first], "v18", 2)

    def test_upload_rejects_changed_duplicate_shard(self):
        with self._workbench() as work:
            first = receipt("east", count=5, delta_bps=100)
            work.execute("upload", {"receipt": first})
            changed = deepcopy(first)
            changed["chunks"] = [rows(0, 5, 101)]
            with self.assertRaisesRegex(ValueError, "conflicts"):
                work.execute("upload", {"receipt": changed})
            self.assertEqual(len(work.execute("receipts", {})), 1)

    def test_upload_is_idempotent_for_identical_replay(self):
        with self._workbench() as work:
            value = receipt("east", count=5)
            work.execute("upload", {"receipt": value})
            generation = work.execute("status", {})["generation"]
            work.execute("upload", {"receipt": value})
            self.assertEqual(work.execute("status", {})["generation"],
                             generation)

    def _workbench(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path

        class Context:
            def __enter__(inner):
                inner.temp = TemporaryDirectory()
                inner.work = Workbench(Path(inner.temp.name) / "r.db")
                inner.work.execute("configure", {"config": config_record(10)})
                return inner.work

            def __exit__(inner, *args):
                inner.temp.cleanup()
                return False

        return Context()
