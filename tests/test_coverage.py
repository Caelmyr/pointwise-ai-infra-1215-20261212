import unittest

from tests.kit import config_record, receipt
from rankgate.coverage.service import difference, incomplete, inspect, scope
from rankgate.intake.service import configure, receive
from rankgate.merge.service import merge


class TestCoverage(unittest.TestCase):
    def setUp(self):
        self.config = configure(config_record())

    def report(self, east=10, west=10):
        receipts = [
            receive(receipt("east", count=east), self.config),
            receive(receipt("west", start=1000, count=west), self.config),
        ]
        gains = merge(self.config, receipts, "v18", 2)
        return inspect(self.config, gains), gains

    def test_complete_cohorts_are_ready(self):
        report, _ = self.report()
        self.assertTrue(report["ready"])
        self.assertEqual(incomplete(report), ())

    def test_partial_west_exposure_is_not_zero_gain(self):
        report, gains = self.report(east=10, west=4)
        self.assertFalse(report["ready"])
        self.assertEqual(report["missing"], {"west": 6})
        self.assertEqual(gains["cohorts"]["west"]["gain_bps"], 100)

    def test_scope_rejects_scope_with_incomplete_candidate(self):
        report, _ = self.report(west=4)
        self.assertFalse(scope(report, ["east", "west"])["all_ready"])

    def test_coverage_difference_marks_newly_ready(self):
        before, _ = self.report(west=4)
        after, _ = self.report(west=10)
        self.assertTrue(difference(before, after)["west"]["newly_ready"])

    def test_missing_exposure_is_monotonic(self):
        first, _ = self.report(west=2)
        second, _ = self.report(west=7)
        self.assertGreater(first["cohorts"]["west"]["missing"],
                           second["cohorts"]["west"]["missing"])

    def test_custom_requirement_is_preserved(self):
        config = configure(config_record(12))
        self.assertEqual(config["cohorts"], {"east": 12, "west": 12})
