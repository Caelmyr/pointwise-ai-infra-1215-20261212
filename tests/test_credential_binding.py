import unittest

from tests.kit import CanaryTest
from rankgate.credential.service import (cohort_release, policy_release,
                                         summary, validate)
from rankgate.workbench import Workbench


class TestCredentialObligationB(CanaryTest):
    """A credential binds only current evidence and complete cohorts."""

    def setUp(self):
        super().setUp()
        self.baseline_snapshot, self.baseline_release = self.scaled_baseline()
        self.candidate = self.partial_candidate()

    def test_low_level_map_release_still_rejects_incomplete_candidate(self):
        record = self.work.ledger.state().snapshots[self.candidate["digest"]]
        config = self.work.ledger.state().configuration
        with self.assertRaisesRegex(ValueError, "incomplete cohort"):
            cohort_release(record, config, "bad", {"east": "v18",
                                                   "west": "v18"})

    def test_low_level_policy_release_requires_baseline_evidence(self):
        record = self.work.ledger.state().snapshots[self.candidate["digest"]]
        config = self.work.ledger.state().configuration
        with self.assertRaisesRegex(ValueError, "baseline evidence"):
            policy_release(record, config, "no-baseline")

    def test_credential_summary_exposes_scope_models_and_evidence(self):
        result = self.send("release", request="candidate-v18",
                           snapshot=self.candidate["digest"])
        detail = summary(result["credential"])
        self.assertEqual(detail["policy"], "cohort-canary")
        self.assertEqual(detail["scope"], "cohort")
        self.assertEqual(detail["model_map"],
                         {"east": "v18", "west": "v17"})
        self.assertEqual(detail["candidate_cohorts"], ["east"])
        self.assertEqual(detail["cohorts"]["east"]["model"], "v18")
        self.assertEqual(detail["cohorts"]["west"]["model"], "v17")

    def test_restart_restores_identical_active_credential(self):
        result = self.send("release", request="candidate-v18",
                           snapshot=self.candidate["digest"])
        restarted = Workbench(self.path)
        self.assertEqual(restarted.execute("active", {}), result["credential"])
        self.assertEqual(validate(result["credential"]), result["credential"])

    def test_failed_release_due_to_stale_snapshot_keeps_old_credential(self):
        self.send("release", request="candidate-v18",
                  snapshot=self.candidate["digest"])
        old_active = self.send("active")
        self.complete_west()
        with self.assertRaisesRegex(ValueError, "current evidence snapshot"):
            self.send("release", request="stale",
                      snapshot=self.candidate["digest"])
        restarted = Workbench(self.path)
        self.assertEqual(restarted.execute("active", {}), old_active)

    def test_evidence_handle_matches_the_sealed_snapshot(self):
        result = self.send("release", request="candidate-v18",
                           snapshot=self.candidate["digest"])
        evidence = result["credential"]["evidence"]
        self.assertEqual(evidence["snapshot"], self.candidate["digest"])
        self.assertEqual(evidence["candidate_cohorts"], ["east"])
        self.assertEqual(evidence["cohorts_covered"], ["east", "west"])

    def test_route_response_is_bound_to_active_snapshot(self):
        result = self.send("release", request="candidate-v18",
                           snapshot=self.candidate["digest"])
        east = self.send("route", cohort="east")
        self.assertEqual(east["snapshot"], result["credential"]["snapshot"])
        self.assertEqual(east["model"], "v18")
        self.assertEqual(east["evidence"]["exposure"], self.REQUIRED)
        west = self.send("route", cohort="west")
        self.assertEqual(west["model"], "v17")
        self.assertEqual(west["evidence"]["snapshot"],
                         self.baseline_snapshot["digest"])
        self.assertTrue(west["evidence"]["ready"])
        self.assertEqual(west["evidence"]["candidate"]["missing"],
                         self.REQUIRED - self.WEST_PARTIAL)
