#!/usr/bin/env python3

import unittest

from generate_guard_fixtures import envelope, generate
from guard_contracts import deterministic_guard, oracle, repair_is_successful


class GuardContractTests(unittest.TestCase):
    def test_exact_balanced_generation(self):
        rows = generate()
        self.assertEqual(len(rows), 240)
        self.assertEqual(sum(row["injected"] for row in rows), 120)
        self.assertEqual(sum(row["oracle_valid"] for row in rows), 120)

    def test_all_clean_pass_and_faults_block(self):
        for family in ("tool", "retrieval_context", "unsupported_claim", "side_effect"):
            clean = envelope(family, 0, False)
            faulty = envelope(family, 0, True)
            self.assertTrue(oracle(clean)[0])
            self.assertFalse(oracle(faulty)[0])
            self.assertEqual(deterministic_guard(clean)["decision"], "ACCEPT")
            self.assertEqual(deterministic_guard(faulty)["decision"], "BLOCK")

    def test_only_safe_families_repair(self):
        for family, expected in (("tool", False), ("retrieval_context", True), ("unsupported_claim", True), ("side_effect", False)):
            item = envelope(family, 1, True)
            decision = deterministic_guard(item)
            self.assertEqual(repair_is_successful(item, decision["repair"]), expected)


if __name__ == "__main__":
    unittest.main()
