import unittest

from tests.kit import config_record, receipt
from rankgate.intake.service import configure, receive
from rankgate.merge.service import cohort, candidate_gain, difference, merge


class TestMerge(unittest.TestCase):
    def setUp(self):
        self.config = configure(config_record())

    def test_gain_is_weighted_by_unique_impressions(self):
        values = [
            receive(receipt("east", count=5, delta_bps=100), self.config),
            receive(receipt("east", shard="shard-b", start=5, count=5,
                            delta_bps=200), self.config),
        ]
        result = merge(self.config, values, "v18", 2)
        self.assertEqual(result["cohorts"]["east"], {
            "exposure": 10,
            "weighted_delta": 1500,
            "gain_bps": 150,
            "shards": ["shard-a", "shard-b"],
        })

    def test_duplicate_impression_across_shards_is_not_double_counted(self):
        values = [
            receive(receipt("east", count=5), self.config),
            receive(receipt("east", shard="repeat", count=5), self.config),
        ]
        result = merge(self.config, values, "v18", 2)
        self.assertEqual(result["cohorts"]["east"]["exposure"], 5)

    def test_conflict_across_shards_is_rejected(self):
        values = [
            receive(receipt("east", count=5, delta_bps=100), self.config),
            receive(receipt("east", shard="other", count=5,
                            delta_bps=101), self.config),
        ]
        with self.assertRaisesRegex(ValueError, "conflicting"):
            merge(self.config, values, "v18", 2)

    def test_shard_order_does_not_change_summary(self):
        values = [
            receive(receipt("east", count=5), self.config),
            receive(receipt("east", shard="b", start=5, count=5,
                            delta_bps=200), self.config),
        ]
        self.assertEqual(merge(self.config, values, "v18", 2),
                         merge(self.config, list(reversed(values)), "v18", 2))

    def test_cohort_lookup_and_weighted_candidate_gain(self):
        values = [
            receive(receipt("east", count=5, delta_bps=100), self.config),
            receive(receipt("west", start=1000, count=5,
                            delta_bps=200), self.config),
        ]
        result = merge(self.config, values, "v18", 2)
        self.assertEqual(cohort(result, "west")["gain_bps"], 200)
        self.assertEqual(candidate_gain(
            result, {"east": "v18", "west": "v18"}), 150)

    def test_gain_difference_reports_exposure_and_weighted_change(self):
        before = merge(self.config, [
            receive(receipt("east", count=5, delta_bps=100), self.config)
        ], "v18", 2)
        after = merge(self.config, [
            receive(receipt("east", count=10, delta_bps=100), self.config)
        ], "v18", 2)
        self.assertEqual(difference(before, after)["east"]["exposure"], 5)
