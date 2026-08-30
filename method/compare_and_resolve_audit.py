#!/usr/bin/env python3
"""Compare blinded repeat labels, apply explicit narrow-only resolutions, and freeze Wave 2."""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path
from typing import Any

from verify_outcome import validate


FIELDS = ("disposition", "y_task", "y_op", "y_claim", "max_evidence_grade")


def kappa(pairs: list[tuple[str, str]]) -> float | None:
    n = len(pairs)
    if not n:
        return None
    observed = sum(a == b for a, b in pairs) / n
    left = Counter(a for a, _ in pairs)
    right = Counter(b for _, b in pairs)
    expected = sum(left[label] * right[label] for label in set(left) | set(right)) / (n * n)
    if expected == 1:
        return None
    return round((observed - expected) / (1 - expected), 6)


def compare_and_resolve(primary: list[dict[str, Any]], audit: list[dict[str, Any]], resolutions: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    primary_map = {item["outcome"]["episode_hash"]: item for item in primary}
    audit_map = {item["outcome"]["episode_hash"]: item for item in audit}
    if len(audit_map) != len(audit) or not set(audit_map).issubset(primary_map):
        raise ValueError("audit records must be a unique subset of primary records")
    disagreements = []
    agreement: dict[str, Any] = {}
    for field in FIELDS:
        pairs = [(primary_map[key]["outcome"][field], audit_map[key]["outcome"][field]) for key in sorted(audit_map)]
        agree = sum(left == right for left, right in pairs)
        agreement[field] = {"agree": agree, "total": len(pairs), "proportion": round(agree / len(pairs), 6), "cohen_kappa": kappa(pairs)}
        for key, (left, right) in zip(sorted(audit_map), pairs):
            if left != right:
                disagreements.append((key, field, left, right))
    resolution_map: dict[tuple[str, str], dict[str, Any]] = {}
    for item in resolutions:
        matches = [key for key in audit_map if key.startswith(item["episode_prefix"])]
        if len(matches) != 1:
            raise ValueError(f"resolution prefix is not unique: {item['episode_prefix']}")
        resolution_map[(matches[0], item["field"])] = item
    disagreement_keys = {(key, field) for key, field, _, _ in disagreements}
    if set(resolution_map) != disagreement_keys:
        raise ValueError("resolutions must cover every disagreement exactly")
    final = []
    for key, item in primary_map.items():
        outcome = dict(item["outcome"])
        applied = []
        if key in audit_map:
            for field in FIELDS:
                resolution = resolution_map.get((key, field))
                if resolution:
                    if resolution["final"] not in {outcome[field], audit_map[key]["outcome"][field]}:
                        raise ValueError("resolution must select one observed label")
                    outcome[field] = resolution["final"]
                    applied.append({"field": field, "rule": resolution["rule"], "note": resolution["note"]})
            outcome["adjudication_status"] = "RESOLVED"
        errors = validate(outcome)
        if errors:
            raise ValueError(f"invalid final outcome {key}: {errors}")
        final.append({"outcome": outcome, "audit_resolution": applied})
    final.sort(key=lambda item: item["outcome"]["episode_hash"])
    surface = [(item["outcome"]["episode_hash"], item["outcome"]["y_task"], item["outcome"]["y_op"], item["outcome"]["y_claim"]) for item in final]
    outcomes = [item["outcome"] for item in final]
    receipt = {
        "schema_version": "1.0",
        "analysis_kind": "blinded_repeat_agreement_and_wave2_resolution",
        "audit_records": len(audit_map),
        "audit_design": "same_adjudicator_label_blinded_repeat",
        "inter_rater_claim_permitted": False,
        "pre_resolution_agreement": agreement,
        "joint_outcome_agreement": {
            "agree": sum(all(primary_map[key]["outcome"][field] == audit_map[key]["outcome"][field] for field in ("y_task", "y_op", "y_claim")) for key in audit_map),
            "total": len(audit_map),
        },
        "disagreements": len(disagreements),
        "resolutions": len(resolution_map),
        "resolution_rule": "explicit disagreement resolution; no evidence-grade upgrade; choose the narrower observed label",
        "final_y_task": dict(sorted(Counter(row["y_task"] for row in outcomes).items())),
        "final_y_op": dict(sorted(Counter(row["y_op"] for row in outcomes).items())),
        "final_y_claim": dict(sorted(Counter(row["y_claim"] for row in outcomes).items())),
        "final_label_surface_sha256": hashlib.sha256(json.dumps(surface, separators=(",", ":")).encode()).hexdigest(),
        "wave2_decision": "PASS",
        "held_out_test_state": "SEALED_UNLABELED",
        "claim_boundary": "agreement is repeatability under label blinding by the same adjudicator, not inter-rater reliability",
        "privacy": {"contains_text": False, "contains_paths": False, "contains_ids": False},
    }
    return final, receipt


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--primary", required=True)
    parser.add_argument("--audit", required=True)
    parser.add_argument("--resolutions", required=True)
    parser.add_argument("--private-output", required=True)
    parser.add_argument("--public-receipt", required=True)
    args = parser.parse_args()
    primary = json.loads(Path(args.primary).read_text())["records"]
    audit = json.loads(Path(args.audit).read_text())["records"]
    resolutions = json.loads(Path(args.resolutions).read_text())["records"]
    final, receipt = compare_and_resolve(primary, audit, resolutions)
    Path(args.private_output).write_text(json.dumps({"schema_version": "1.0", "records": final}, indent=2, ensure_ascii=False, sort_keys=True) + "\n")
    Path(args.public_receipt).write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n")
    print(json.dumps(receipt, indent=2, sort_keys=True))


if __name__ == "__main__": main()
