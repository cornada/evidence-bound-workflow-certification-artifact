#!/usr/bin/env python3

import json
import tempfile
import unittest
from pathlib import Path

from prepare_heldout_adjudication import prepare, sha256_file


class HeldoutPreparationTests(unittest.TestCase):
    def test_prediction_hash_must_match(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            features = root / "features.json"
            predictions = root / "predictions.json"
            receipt = root / "receipt.json"
            features.write_text(json.dumps({"records": []}))
            predictions.write_text(json.dumps({"records": []}))
            receipt.write_text(json.dumps({
                "state": "TEST_OUTCOMES_STILL_SEALED",
                "test_predictions_frozen": True,
                "private_predictions_sha256": "0" * 64,
            }))
            with self.assertRaisesRegex(RuntimeError, "hash"):
                prepare(root, features, predictions, receipt)

    def test_absent_freeze_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            features = root / "features.json"
            predictions = root / "predictions.json"
            receipt = root / "receipt.json"
            features.write_text(json.dumps({"records": []}))
            predictions.write_text(json.dumps({"records": []}))
            receipt.write_text(json.dumps({
                "state": "NOT_FROZEN",
                "test_predictions_frozen": False,
                "private_predictions_sha256": sha256_file(predictions),
            }))
            with self.assertRaisesRegex(RuntimeError, "freeze"):
                prepare(root, features, predictions, receipt)


if __name__ == "__main__":
    unittest.main()
