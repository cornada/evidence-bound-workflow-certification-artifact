#!/usr/bin/env python3
"""Open the held-out semantic worklist only after verifying prediction freeze."""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

from prepare_primary_adjudication import make_worklist
from segment_packets import reconstruct
from select_primary_episodes import select


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare(packet_root: Path, feature_path: Path, prediction_path: Path, freeze_receipt_path: Path):
    features = json.loads(feature_path.read_text())
    predictions = json.loads(prediction_path.read_text())
    freeze = json.loads(freeze_receipt_path.read_text())
    if freeze.get("state") != "TEST_OUTCOMES_STILL_SEALED" or not freeze.get("test_predictions_frozen"):
        raise RuntimeError("public prediction freeze is absent")
    if freeze.get("private_predictions_sha256") != sha256_file(prediction_path):
        raise RuntimeError("private prediction hash does not match public freeze receipt")
    test_feature_hashes = {
        row["episode_hash"] for row in features["records"] if row["split"] == "test"
    }
    test_prediction_hashes = {
        row["episode_hash"] for row in predictions["records"] if row["split"] == "test"
    }
    if len(test_feature_hashes) != 30 or test_feature_hashes != test_prediction_hashes:
        raise RuntimeError("held-out feature/prediction join is not exact")

    candidates = []
    for path in sorted((packet_root / "sealed-test").glob("*.json")):
        packet = json.loads(path.read_text())
        if packet["split"] != "test":
            raise RuntimeError("non-test packet in sealed-test directory")
        candidates.extend(reconstruct(packet))
    selected = select(candidates)
    if {row["episode_hash"] for row in selected} != test_feature_hashes:
        raise RuntimeError("semantic reconstruction does not reproduce frozen test primary selection")
    if len(selected) != 30:
        raise RuntimeError("expected exactly 30 selected test episodes")
    return selected, make_worklist(selected)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--packet-root", required=True)
    parser.add_argument("--features", required=True)
    parser.add_argument("--predictions", required=True)
    parser.add_argument("--freeze-receipt", required=True)
    parser.add_argument("--private-primary", required=True)
    parser.add_argument("--private-worklist", required=True)
    parser.add_argument("--public-receipt", required=True)
    args = parser.parse_args()
    selected, worklist = prepare(
        Path(args.packet_root),
        Path(args.features),
        Path(args.predictions),
        Path(args.freeze_receipt),
    )
    primary_path = Path(args.private_primary)
    worklist_path = Path(args.private_worklist)
    primary_path.write_text(json.dumps({"schema_version": "1.0", "episodes": selected}, indent=2, ensure_ascii=False, sort_keys=True) + "\n")
    worklist_path.write_text(json.dumps({"schema_version": "1.0", "state": "HELDOUT_ADJUDICATION_PENDING", "records": worklist}, indent=2, ensure_ascii=False, sort_keys=True) + "\n")
    drafts = Counter(item["outcome"]["y_op"] for item in worklist)
    public = {
        "schema_version": "1.0",
        "analysis_kind": "heldout_semantic_unseal_after_prediction_freeze",
        "records": len(worklist),
        "audit_subset_records": sum(bool(item["context"]["audit_subset"]) for item in worklist),
        "operational_drafts": dict(sorted(drafts.items())),
        "semantic_task_labels": {"UNCERTIFIED": len(worklist)},
        "prediction_freeze_verified": True,
        "frozen_prediction_sha256": sha256_file(Path(args.predictions)),
        "private_primary_sha256": sha256_file(primary_path),
        "private_worklist_sha256": sha256_file(worklist_path),
        "state": "HELDOUT_SEMANTIC_ADJUDICATION_OPEN",
        "claim_boundary": "unsealing occurred only after exact structural/prediction hash verification; no outcome result is reported",
        "privacy": {"contains_text": False, "contains_paths": False, "contains_ids": False},
    }
    Path(args.public_receipt).write_text(json.dumps(public, indent=2, sort_keys=True) + "\n")
    print(json.dumps(public, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
