#!/usr/bin/env python3
"""Prepare the frozen nine-record local external repeat audit."""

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
    worklist = json.loads(Path(args.worklist).read_text())["records"]
    audit = prepare(worklist)
    if len(audit) != 9:
        raise RuntimeError(f"expected frozen nine-record audit subset, got {len(audit)}")
    Path(args.private_output).write_text(
        json.dumps({"schema_version": "1.0", "state": "LOCAL_EXTERNAL_BLINDED_AUDIT_PENDING", "records": audit}, indent=2, ensure_ascii=False, sort_keys=True) + "\n"
    )
    surface = [(row["audit_index"], row["context"]["episode_hash"], row["context"]["person"]) for row in audit]
    receipt = {
        "schema_version": "1.0",
        "analysis_kind": "local_external_same_adjudicator_blinded_repeat_queue",
        "records": len(audit),
        "by_harness": dict(sorted(Counter(row["context"]["person"] for row in audit).items())),
        "primary_labels_hidden": True,
        "structural_operational_suggestions_hidden": True,
        "external_split_only": True,
        "aggregate_audit_queue_sha256": hashlib.sha256(json.dumps(surface, separators=(",", ":")).encode()).hexdigest(),
        "claim_boundary": "same-adjudicator label-blinded repeat; not inter-rater reliability",
        "privacy": {"contains_text": False, "contains_paths": False, "contains_ids": False},
    }
    Path(args.public_receipt).write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n")
    print(json.dumps(receipt, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
