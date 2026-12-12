import unittest
from copy import deepcopy

from tests.kit import config_record, receipt
from rankgate.intake.service import configure, receive
from rankgate.snapshot.contracts import EvidenceSnapshot
from rankgate.snapshot.service import build, compare, summary, validate


class TestSnapshot(unittest.TestCase):
    def setUp(self):
        self.config = configure(config_record())

    def partial(self):
        receipts = [
            receive(receipt("east", count=10), self.config),
            receive(receipt("west", start=1000, count=4), self.config),
        ]
        return build(self.config, receipts, "v18", 2)

    def test_partial_snapshot_retains_ready_and_missing_cohorts(self):
        record = self.partial()
        self.assertFalse(record["coverage"]["ready"])
        self.assertTrue(record["coverage"]["cohorts"]["east"]["ready"])
        self.assertFalse(record["coverage"]["cohorts"]["west"]["ready"])

    def test_snapshot_checksum_detects_gain_tampering(self):
        record = self.partial()
        changed = deepcopy(record)
        changed["cohorts"]["east"]["gain_bps"] = 999
        with self.assertRaisesRegex(ValueError, "checksum"):
            EvidenceSnapshot.from_record(changed)

    def test_validation_reports_missing_cohorts(self):
        record = self.partial()
        self.assertEqual(validate(record, self.config)["missing"], {"west": 6})

    def test_model_must_be_baseline_or_candidate(self):
        raw = receipt("east")
        raw["model"] = "v99"
        with self.assertRaisesRegex(ValueError, "unknown ranking"):
            receive(raw, self.config)

    def test_summary_exposes_per_cohort_ready_state(self):
        result = summary(self.partial())
        self.assertEqual(result["cohorts"]["east"]["gain_bps"], 100)
        self.assertFalse(result["cohorts"]["west"]["ready"])

    def test_source_comparison_detects_evidence_handle_changes(self):
        first = self.partial()
        receipts = [
            receive(receipt("east", count=10), self.config),
            receive(receipt("west", start=1000, count=10), self.config),
        ]
        second = build(self.config, receipts, "v18", 2)
        self.assertIn("west:shard-a", compare(first, second)["sources"])
