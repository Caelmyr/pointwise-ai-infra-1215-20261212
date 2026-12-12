import unittest
from copy import deepcopy

from tests.kit import CanaryTest, config_record, receipt
from rankgate.credential.service import validate
from rankgate.ledger.contracts import Conflict
from rankgate.workbench import Workbench


class TestCanaryRelease(CanaryTest):
    def setUp(self):
        super().setUp()
        self.baseline_snapshot, self.baseline_release = self.scaled_baseline()
        self.candidate = self.partial_candidate()

    def canary(self, request="candidate-v18"):
        return self.send("release", request=request,
                         snapshot=self.candidate["digest"])

    def test_canary_credential_binds_each_cohort_to_its_model(self):
        result = self.canary()
        credential = result["credential"]
        self.assertEqual(result["decision"], "canary")
        self.assertEqual(credential["scope"], "cohort")
        self.assertEqual(credential["model_map"]["mapping"],
                         {"east": "v18", "west": "v17"})
        self.assertEqual(credential["supersedes"],
                         self.baseline_release["credential"]["digest"])
        self.assertEqual(credential["evidence"]["candidate_cohorts"], ["east"])
        self.assertEqual(credential["evidence"]["retained_cohorts"], ["west"])

    def test_canary_evidence_records_both_cohorts(self):
        credential = self.canary()["credential"]
        east = credential["evidence"]["cohorts"]["east"]
        west = credential["evidence"]["cohorts"]["west"]
        self.assertEqual((east["model"], east["exposure"], east["gain_bps"]),
                         ("v18", self.REQUIRED, 100))
        self.assertTrue(east["ready"])
        self.assertEqual(west["model"], "v17")
        self.assertEqual(west["snapshot"], self.baseline_snapshot["digest"])
        self.assertEqual(west["candidate"]["exposure"], self.WEST_PARTIAL)
        self.assertEqual(west["candidate"]["missing"],
                         self.REQUIRED - self.WEST_PARTIAL)
        self.assertEqual(west["candidate"]["gain_bps"], 80)
        self.assertFalse(west["candidate"]["ready"])

    def test_canary_routes_per_cohort_after_restart(self):
        self.canary()
        restarted = Workbench(self.path)
        self.assertEqual(
            restarted.execute("route", {"cohort": "east"})["model"], "v18")
        self.assertEqual(
            restarted.execute("route", {"cohort": "west"})["model"], "v17")
        self.assertEqual(
            restarted.execute("active", {})["model_map"]["mapping"],
            {"east": "v18", "west": "v17"})

    def test_canary_supersedes_baseline_and_keeps_history(self):
        result = self.canary()
        self.assertEqual(self.send("active"),
                         result["credential"])
        self.assertNotEqual(result["credential"]["digest"],
                            self.baseline_release["credential"]["digest"])

    def test_hold_record_names_missing_cohort_and_exposure(self):
        result = self.canary()
        holds = self.send("hold")
        self.assertEqual(len(holds), 1)
        record = holds[0]
        self.assertEqual(record["decision"], "canary")
        self.assertEqual(record["credential"],
                         result["credential"]["digest"])
        self.assertEqual(record["ready_cohorts"], ["east"])
        self.assertEqual(record["retained_cohorts"], ["west"])
        self.assertEqual(record["missing"], [{
            "cohort": "west",
            "observed": self.WEST_PARTIAL,
            "required": self.REQUIRED,
            "missing": self.REQUIRED - self.WEST_PARTIAL,
            "gain_bps": 80,
            "weighted_delta": self.WEST_PARTIAL * 80,
            "baseline": record["missing"][0]["baseline"],
        }])
        self.assertEqual(record["missing"][0]["baseline"]["model"], "v17")

    def test_hold_survives_restart(self):
        self.canary()
        restarted = Workbench(self.path)
        self.assertEqual(restarted.execute("hold", {}), self.send("hold"))

    def test_complete_candidate_promotes_to_global_release(self):
        self.canary()
        complete = self.complete_west()
        promoted = self.send("release", request="candidate-v18-complete",
                             snapshot=complete["digest"])
        self.assertEqual(promoted["decision"], "release")
        self.assertEqual(promoted["credential"]["scope"], "global")
        self.assertEqual(promoted["credential"]["model_map"]["mapping"],
                         {"east": "v18", "west": "v18"})
        restarted = Workbench(self.path)
        for cohort in ("east", "west"):
            self.assertEqual(
                restarted.execute("route", {"cohort": cohort})["model"],
                "v18")

    def test_promotion_marks_the_canary_hold_as_superseded(self):
        canary = self.canary()["credential"]
        complete = self.complete_west()
        promoted = self.send("release", request="candidate-v18-complete",
                             snapshot=complete["digest"])
        holds = {record["credential"]: record for record in self.send("hold")}
        self.assertEqual(holds[canary["digest"]]["superseded_by"],
                         promoted["credential"]["digest"])
        restarted = Workbench(self.path)
        self.assertEqual(
            {record["credential"]: record for record in
             restarted.execute("hold", {})}[canary["digest"]]["superseded_by"],
            promoted["credential"]["digest"])

    def test_canary_request_cannot_choose_policy(self):
        with self.assertRaisesRegex(ValueError, "fixed by the deployment"):
            self.send("release", request="candidate-v18",
                      snapshot=self.candidate["digest"], policy="global-hold")
        self.assertEqual(self.send("active"),
                         self.baseline_release["credential"])

    def test_generation_precondition_is_enforced_for_canary(self):
        status = self.send("status")
        with self.assertRaises(Conflict):
            self.work.execute("release", {
                "request": "stale", "snapshot": self.candidate["digest"],
                "generation": status["generation"] - 1})

    def test_tampered_canary_evidence_is_rejected(self):
        credential = self.canary()["credential"]
        changed = deepcopy(credential)
        changed["evidence"]["cohorts"]["west"]["model"] = "v18"
        with self.assertRaisesRegex(ValueError, "checksum"):
            validate(changed)

    def test_failed_release_does_not_replace_active_credential(self):
        other = self.send("snapshot", model="v18", evidence_generation=2)
        self.assertEqual(other["digest"], self.candidate["digest"])
        with self.assertRaises(ValueError):
            self.send("release", request="candidate-v18",
                      snapshot="0" * 64)
        self.assertEqual(self.send("active"),
                         self.baseline_release["credential"])

    def test_release_rejects_snapshot_older_than_receipts(self):
        self.canary()
        self.complete_west()
        with self.assertRaisesRegex(ValueError, "current evidence snapshot"):
            self.send("release", request="stale-snapshot",
                      snapshot=self.candidate["digest"])

    def test_integrity_passes_for_canary_state(self):
        self.canary()
        report = self.send("integrity")
        self.assertTrue(report["healthy"], report["problems"])
