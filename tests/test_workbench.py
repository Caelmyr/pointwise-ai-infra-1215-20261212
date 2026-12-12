import unittest

from tests.kit import WorkbenchTest, config_record
from rankgate.__main__ import respond
from rankgate.ledger.contracts import Conflict
from rankgate.workbench import Workbench


class TestWorkbench(WorkbenchTest):
    def test_baseline_release_routes_correct_model_after_restart(self):
        _, release = self.baseline()
        restarted = Workbench(self.path)
        self.assertEqual(
            restarted.execute("route", {"cohort": "east"})["model"], "v17")
        self.assertEqual(restarted.execute("active", {}),
                         release["credential"])

    def test_partial_candidate_release_switches_only_complete_cohorts(self):
        _, release = self.baseline()
        for index in range(2):
            self.send("upload", receipt=self._receipt(
                "east", index * 5, 5, 100, shard=f"east-{index}"))
        self.send("upload", receipt=self._receipt(
            "west", 10000, 4, 80, shard="west-0"))
        partial = self.send("snapshot", model="v18", evidence_generation=2)
        result = self.send("release", request="candidate",
                           snapshot=partial["digest"])
        self.assertEqual(result["credential"]["scope"], "cohort")
        self.assertEqual(result["credential"]["model_map"]["mapping"],
                         {"east": "v18", "west": "v17"})
        self.assertEqual(result["supersedes"], release["credential"]["digest"])
        restarted = Workbench(self.path)
        self.assertEqual(
            restarted.execute("route", {"cohort": "east"})["model"], "v18")
        self.assertEqual(
            restarted.execute("route", {"cohort": "west"})["model"], "v17")

    def test_release_replay_is_idempotent(self):
        _, release = self.baseline()
        generation = self.send("status")["generation"]
        again = self.send("release", request="baseline",
                          snapshot=release["credential"]["snapshot"])
        self.assertEqual(again, release)
        self.assertEqual(self.send("status")["generation"], generation)

    def test_release_request_cannot_switch_snapshot(self):
        snapshot, _ = self.baseline()
        self.send("upload", receipt=self._receipt("east", 0, 5, 100))
        candidate = self.send("snapshot", model="v18", evidence_generation=2)
        with self.assertRaisesRegex(ValueError, "another snapshot"):
            self.send("release", request="baseline",
                      snapshot=candidate["digest"])

    def test_http_routes_expose_release_and_route(self):
        routes = respond(self.work, "GET", "/routes", {})[1]["post"]
        self.assertIn("/api/release", routes)
        self.assertIn("/api/route", routes)
        self.assertEqual(respond(self.work, "POST", "/api/nope", {})[0], 404)

    def test_status_reports_candidate_and_active_baseline(self):
        self.baseline()
        self.send("upload", receipt=self._receipt("east", 0, 5, 100))
        status = self.send("status")
        self.assertEqual(status["active"]["model_map"],
                         {"east": "v17", "west": "v17"})
        self.assertIn("v18", status["models"]["east"])

    def test_receipts_are_persistent_and_deduplicated(self):
        self.baseline()
        receipts = self.send("receipts")
        self.assertEqual(len(receipts), 4)
        self.assertEqual(len({row["key"] for row in receipts}), 4)

    def test_expected_ledger_conflict_is_reported(self):
        self.baseline()
        with self.assertRaisesRegex(Conflict, "changed"):
            self.work.execute("snapshot", {
                "model": "v17", "evidence_generation": 1, "generation": 0})

    def _receipt(self, cohort, start, count, delta, shard="new"):
        from tests.kit import receipt
        return receipt(cohort, "v18", 2, shard, start, count, delta)
