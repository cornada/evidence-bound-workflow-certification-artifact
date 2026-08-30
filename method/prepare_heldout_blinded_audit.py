#!/usr/bin/env python3
"""Prepare the frozen eight-record held-out audit subset with labels hidden."""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

from prepare_blinded_audit import prepare


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--worklist", required=True)
    parser.add_argument("--private-output", required=True)
    parser.add_argument("--public-receipt", required=True)
    args = parser.parse_args()
    worklist = json.loads(Path(args.worklist).read_text())
    if worklist.get("state") != "HELDOUT_ADJUDICATION_PENDING":
        raise RuntimeError("expected post-freeze held-out adjudication worklist")
    audit = prepare(worklist["records"])
    if len(audit) != 8 or any(row["context"]["split"] != "test" for row in audit):
        raise RuntimeError("expected exact frozen eight-record test audit subset")
    private = {"schema_version": "1.0", "state": "HELDOUT_BLINDED_AUDIT_PENDING", "records": audit}
    private_path = Path(args.private_output)
    private_path.write_text(json.dumps(private, indent=2, ensure_ascii=False, sort_keys=True) + "\n")
    surface = [(row["audit_index"], row["context"]["episode_hash"]) for row in audit]
    receipt = {
        "schema_version": "1.0",
        "analysis_kind": "heldout_blinded_repeat_queue",
        "records": len(audit),
        "by_split": dict(sorted(Counter(row["context"]["split"] for row in audit).items())),
        "primary_labels_hidden": True,
        "structural_operational_suggestions_hidden": True,
        "model_predictions_hidden": True,
        "aggregate_queue_sha256": hashlib.sha256(json.dumps(surface, separators=(",", ":")).encode()).hexdigest(),
        "private_worklist_sha256": hashlib.sha256(private_path.read_bytes()).hexdigest(),
        "claim_boundary": "same-adjudicator label-blinded repeat; not an independent or inter-rater audit",
        "privacy": {"contains_text": False, "contains_paths": False, "contains_ids": False},
    }
    Path(args.public_receipt).write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n")
    print(json.dumps(receipt, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
