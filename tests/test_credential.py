import unittest
from copy import deepcopy

from tests.kit import config_record, receipt
from rankgate.credential.service import (cohort_release, difference,
                                         global_release, summary, validate)
from rankgate.intake.service import configure, receive
from rankgate.snapshot.service import build


class TestCredential(unittest.TestCase):
    def setUp(self):
        self.config = configure(config_record())
        baseline_receipts = [
            receive(receipt(cohort, "v17", 1,
                            start=0 if cohort == "east" else 1000,
                            count=10, delta_bps=0), self.config)
            for cohort in self.config["cohorts"]
        ]
        self.baseline = build(self.config, baseline_receipts, "v17", 1)
        candidate_receipts = [
            receive(receipt("east", count=10), self.config),
            receive(receipt("west", start=1000, count=4), self.config),
        ]
        self.partial = build(self.config, candidate_receipts, "v18", 2)

    def test_global_release_of_baseline_uses_v17_for_all_cohorts(self):
        cert = global_release(
            self.baseline, self.config, "baseline")
        self.assertEqual(cert["model_map"]["mapping"],
                         {"east": "v17", "west": "v17"})
        self.assertEqual(validate(cert), cert)

    def test_partial_candidate_cannot_global_release(self):
        with self.assertRaisesRegex(ValueError, "complete cohort"):
            global_release(self.partial, self.config, "partial")

    def test_cohort_release_accepts_only_complete_candidate_cohort(self):
        cert = cohort_release(
            self.partial, self.config, "canary",
            {"east": "v18", "west": "v17"})
        self.assertEqual(cert["model_map"]["mapping"],
                         {"east": "v18", "west": "v17"})
        self.assertEqual(cert["scope"], "cohort")

    def test_incomplete_candidate_assignment_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "incomplete cohort"):
            cohort_release(
                self.partial, self.config, "bad-canary",
                {"east": "v18", "west": "v18"})

    def test_credential_checksum_detects_mapping_tampering(self):
        cert = cohort_release(
            self.partial, self.config, "canary",
            {"east": "v18", "west": "v17"})
        changed = deepcopy(cert)
        changed["model_map"]["mapping"]["west"] = "v18"
        with self.assertRaisesRegex(ValueError, "checksum"):
            validate(changed)

    def test_credential_difference_reports_scope_and_supersession(self):
        old = global_release(self.baseline, self.config, "baseline")
        new = cohort_release(
            self.partial, self.config, "canary",
            {"east": "v18", "west": "v17"}, supersedes=old["digest"])
        result = difference(old, new)
        self.assertEqual(result["mapping"]["east"],
                         {"before": "v17", "after": "v18"})
        self.assertEqual(result["supersedes"], old["digest"])
