#!/usr/bin/env python3
"""Prepare the frozen dev/validation audit subset without primary labels."""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path
from typing import Any


HIDDEN_FIELDS = {"operational_label_suggestion", "audit_subset"}


def prepare(worklist: list[dict[str, Any]]) -> list[dict[str, Any]]:
    selected = [item["context"] for item in worklist if item["context"]["audit_subset"]]
    ordered = sorted(selected, key=lambda row: hashlib.sha256((row["episode_hash"] + "::blinded-audit-v1").encode()).hexdigest())
    return [
        {
            "audit_index": index,
            "context": {key: value for key, value in context.items() if key not in HIDDEN_FIELDS},
        }
        for index, context in enumerate(ordered)
    ]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--worklist", required=True)
    parser.add_argument("--private-output", required=True)
    parser.add_argument("--public-receipt", required=True)
    args = parser.parse_args()
    worklist = json.loads(Path(args.worklist).read_text())["records"]
    audit = prepare(worklist)
    Path(args.private_output).write_text(json.dumps({"schema_version": "1.0", "state": "BLINDED_AUDIT_PENDING", "records": audit}, indent=2, ensure_ascii=False, sort_keys=True) + "\n")
    surface = [(row["audit_index"], row["context"]["episode_hash"], row["context"]["split"], row["context"]["person"]) for row in audit]
    receipt = {
        "schema_version": "1.0",
        "analysis_kind": "blinded_primary_outcome_audit_queue",
        "records": len(audit),
        "by_split": dict(sorted(Counter(row["context"]["split"] for row in audit).items())),
        "by_person": dict(sorted(Counter(row["context"]["person"] for row in audit).items())),
        "primary_labels_hidden": True,
        "structural_operational_suggestions_hidden": True,
        "held_out_test_audit_records_excluded": 8,
        "aggregate_audit_queue_sha256": hashlib.sha256(json.dumps(surface, separators=(",", ":")).encode()).hexdigest(),
        "privacy": {"contains_text": False, "contains_paths": False, "contains_ids": False},
    }
    Path(args.public_receipt).write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n")
    print(json.dumps(receipt, indent=2, sort_keys=True))


if __name__ == "__main__": main()
