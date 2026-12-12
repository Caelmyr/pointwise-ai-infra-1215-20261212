import unittest

from tests.kit import WorkbenchTest, config_record
from rankgate.ledger.contracts import Conflict
from rankgate.ledger.service import Ledger


class TestLedger(WorkbenchTest):
    def test_configuration_survives_new_connection(self):
        self.send("configure", config=config_record())
        self.assertEqual(Ledger(self.path).describe()["experiment"],
                         "rank-exp")

    def test_noop_build_keeps_generation(self):
        result = self.work.ledger.apply("inspect", lambda state: {"ok": True})
        self.assertEqual(result["generation"], 0)
        self.assertEqual(self.work.execute("history", {}), [])

    def test_stale_generation_is_refused(self):
        self.send("configure", config=config_record())
        with self.assertRaisesRegex(Conflict, "changed"):
            self.work.execute("configure", {
                "config": config_record(), "generation": 0})

    def test_exception_rolls_back_configuration(self):
        def broken(state):
            state.configuration = {"experiment": "partial"}
            raise ValueError("interrupted")
        with self.assertRaisesRegex(ValueError, "interrupted"):
            self.work.ledger.apply("broken", broken)
        self.assertIsNone(self.work.ledger.state().configuration)

    def test_history_records_committed_action(self):
        self.send("configure", config=config_record())
        self.assertEqual(self.send("history")[0]["action"], "configure")

    def test_integrity_checks_active_credential(self):
        self.baseline()
        self.assertTrue(self.send("integrity")["healthy"])
