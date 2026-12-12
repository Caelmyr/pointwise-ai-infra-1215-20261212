import unittest
from copy import deepcopy

from tests.kit import config_record, receipt, rows
from rankgate.intake.service import configure, receive


class TestIntake(unittest.TestCase):
    def setUp(self):
        self.config = configure(config_record())

    def test_config_sorts_cohorts(self):
        raw = config_record()
        raw["cohorts"] = {"west": 10, "east": 12}
        result = configure(raw)
        self.assertEqual(result["cohorts"], {"east": 12, "west": 10})

    def test_chunk_order_does_not_change_receipt_identity(self):
        values = rows(0, 10)
        first = receive(receipt("east", chunks=[values]), self.config)
        second = receive(
            receipt("east", chunks=[values[5:], values[:5][::-1]]), self.config)
        self.assertEqual(first["digest"], second["digest"])

    def test_duplicate_impression_is_collapsed(self):
        values = rows(0, 2)
        record = receive(receipt(
            "east", chunks=[[values[0], values[0], values[1]]]), self.config)
        self.assertEqual(len(record["rows"]), 2)

    def test_conflicting_duplicate_is_rejected(self):
        values = rows(0, 2)
        changed = deepcopy(values[0])
        changed["delta_bps"] = 900
        with self.assertRaisesRegex(ValueError, "conflicting"):
            receive(receipt("east", chunks=[[values[0], changed]]), self.config)

    def test_unknown_cohort_model_and_empty_shard_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "undeclared"):
            receive(receipt("roof"), self.config)
        with self.assertRaisesRegex(ValueError, "unknown ranking"):
            receive(receipt("east", model="v99"), self.config)
        with self.assertRaisesRegex(ValueError, "no impressions"):
            receive(receipt("east", chunks=[[]]), self.config)

    def test_receipt_requires_experiment_and_shard(self):
        raw = receipt("east")
        raw["experiment"] = "other"
        with self.assertRaisesRegex(ValueError, "another experiment"):
            receive(raw, self.config)
