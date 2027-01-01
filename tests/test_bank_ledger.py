import importlib.util
from pathlib import Path
import unittest

SPEC = importlib.util.spec_from_file_location(
    "ledger", Path(__file__).resolve().parents[1] / "code/python/bank_ledger.py"
)
ledger = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ledger)


class BankLedgerTest(unittest.TestCase):
    def test_separate_equal_revision_deposits_merge_once(self):
        old = {"coins": 0, "revision": 0}
        a = ledger.deposit(ledger.account(old), "solo-a", 25, 150)
        b = ledger.deposit(ledger.account(old), "solo-b", 50, 150)
        merged = ledger.merge(a, b)
        self.assertEqual(ledger.summary(merged), {"coins": 75, "blocked": False})
        self.assertEqual(ledger.merge(merged, a), merged)
        self.assertEqual(ledger.merge(a, b), ledger.merge(b, a))

    def test_partial_claim_keeps_overflow_after_concurrent_deposits(self):
        a = ledger.deposit(ledger.account(), "a", 50, 75)
        b = ledger.deposit(ledger.account(), "b", 50, 75)
        merged = ledger.merge(a, b)
        plan = ledger.plan_claim(merged, 75)
        self.assertEqual(sum(plan.values()), 75)
        paid = ledger.claim(merged, "new-run", plan)
        self.assertEqual(ledger.summary(paid)["coins"], 25)
        self.assertEqual(ledger.claim(paid, "new-run", plan), paid)

    def test_stale_claim_rejected_and_offline_conflict_held(self):
        a = ledger.deposit(ledger.account(), "deposit", 50, 150)
        plan = ledger.plan_claim(a, 150)
        first = ledger.claim(a, "run-1", plan)
        self.assertIsNone(ledger.claim(first, "run-2", plan))
        offline = ledger.claim(a, "run-2", plan)
        conflict = ledger.merge(first, offline)
        self.assertTrue(ledger.summary(conflict)["blocked"])
        self.assertEqual(ledger.plan_claim(conflict, 150), {})

    def test_consumed_migrated_balance_cannot_be_restored(self):
        old = {"coins": 50, "revision": 1}
        value = ledger.account(old)
        paid = ledger.claim(value, "run", ledger.plan_claim(value, 150))
        self.assertEqual(ledger.summary(ledger.merge(paid, old)), {"coins": 0, "blocked": False})


if __name__ == "__main__":
    unittest.main()
