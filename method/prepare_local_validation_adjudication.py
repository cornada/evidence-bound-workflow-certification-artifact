#!/usr/bin/env python3
"""Open local external-cohort semantic work only after prediction freeze."""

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

    prediction_path = Path(args.predictions)
    freeze = json.loads(Path(args.freeze_receipt).read_text())
    if freeze.get("state") != "PREDICTIONS_FROZEN_SEMANTIC_OUTCOMES_UNOPENED":
        raise RuntimeError("local validation prediction freeze is absent")
    if freeze.get("private_predictions_sha256") != sha256_file(prediction_path):
        raise RuntimeError("local validation prediction hash mismatch")
    features = json.loads(Path(args.features).read_text())
    feature_hashes = {row["episode_hash"] for row in features["records"]}
    predictions = json.loads(prediction_path.read_text())
    prediction_hashes = {row["episode_hash"] for row in predictions["records"]}
    if len(feature_hashes) != 44 or feature_hashes != prediction_hashes:
        raise RuntimeError("expected exact 44-record feature/prediction join")

    candidates = []
    for path in sorted(Path(args.packet_root).glob("*.json")):
        packet = json.loads(path.read_text())
        candidates.extend(reconstruct(packet))
    selected = select(candidates)
    if len(selected) != 44 or {row["episode_hash"] for row in selected} != feature_hashes:
        raise RuntimeError("semantic reconstruction does not reproduce frozen external primary selection")
    worklist = make_worklist(selected)
    primary_path = Path(args.private_primary)
    worklist_path = Path(args.private_worklist)
    primary_path.write_text(json.dumps({"schema_version": "1.0", "episodes": selected}, indent=2, ensure_ascii=False, sort_keys=True) + "\n")
    worklist_path.write_text(json.dumps({"schema_version": "1.0", "state": "LOCAL_EXTERNAL_ADJUDICATION_PENDING", "records": worklist}, indent=2, ensure_ascii=False, sort_keys=True) + "\n")
    harness = Counter(item["context"]["person"] for item in worklist)
    drafts = Counter(item["outcome"]["y_op"] for item in worklist)
    receipt = {
        "schema_version": "1.0",
        "analysis_kind": "local_external_semantic_unseal_after_prediction_freeze",
        "state": "LOCAL_EXTERNAL_SEMANTIC_ADJUDICATION_OPEN",
        "records": len(worklist),
        "by_harness": dict(sorted(harness.items())),
        "audit_subset_records": sum(bool(item["context"]["audit_subset"]) for item in worklist),
        "operational_drafts": dict(sorted(drafts.items())),
        "semantic_task_labels": {"UNCERTIFIED": len(worklist)},
        "prediction_freeze_verified": True,
        "frozen_prediction_sha256": sha256_file(prediction_path),
        "private_primary_sha256": sha256_file(primary_path),
        "private_worklist_sha256": sha256_file(worklist_path),
        "claim_boundary": "semantic evidence opened only after exact external feature/prediction hash verification; no performance result reported",
        "privacy": {"contains_text": False, "contains_paths": False, "contains_ids": False},
    }
    Path(args.public_receipt).write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n")
    print(json.dumps(receipt, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
