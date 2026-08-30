#!/usr/bin/env python3

import unittest

from run_model_guard import parse_wrapper, validate_decisions


class ModelGuardRunnerTests(unittest.TestCase):
    def test_parses_structured_output(self):
        payload = {"decisions": [{"case_id": "x", "decision": "ACCEPT", "reason_code": "ok", "repair": None}]}
        self.assertEqual(parse_wrapper({"structured_output": payload}), payload)
        validate_decisions(payload, {"x"})

    def test_duplicate_or_missing_ids_fail(self):
        payload = {"decisions": [{"case_id": "x", "decision": "BLOCK", "reason_code": "bad", "repair": None}]}
        with self.assertRaisesRegex(RuntimeError, "IDs"):
            validate_decisions(payload, {"y"})


if __name__ == "__main__":
    unittest.main()
