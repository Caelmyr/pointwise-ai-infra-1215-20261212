import unittest

from tests.kit import config_record
from rankgate.intake.service import configure
from rankgate.routing.service import (baseline_global, build, difference,
                                      resolve)


class TestRouting(unittest.TestCase):
    def setUp(self):
        self.config = configure(config_record())

    def test_mapping_must_cover_every_cohort(self):
        with self.assertRaisesRegex(ValueError, "every cohort"):
            build(self.config, {"east": "v18"})

    def test_unknown_model_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "unknown ranking"):
            build(self.config, {"east": "v99", "west": "v18"})

    def test_mixed_mapping_resolves_each_cohort(self):
        record = build(self.config, {"east": "v18", "west": "v17"})
        self.assertEqual(resolve(record, "east"), "v18")
        self.assertEqual(resolve(record, "west"), "v17")

    def test_unknown_cohort_lookup_is_rejected(self):
        record = baseline_global(self.config)
        with self.assertRaisesRegex(ValueError, "requested cohort"):
            resolve(record, "roof")

    def test_mapping_difference_reports_changed_cohorts(self):
        before = baseline_global(self.config)
        after = build(self.config, {"east": "v18", "west": "v17"})
        self.assertEqual(difference(before, after), {
            "east": {"before": "v17", "after": "v18"}})

    def test_baseline_map_uses_baseline_model(self):
        record = baseline_global(self.config)
        self.assertEqual(record["mapping"], {"east": "v17", "west": "v17"})
