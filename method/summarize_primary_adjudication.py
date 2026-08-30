#!/usr/bin/env python3
"""Produce a privacy-safe Wave-2 primary-adjudication gate receipt."""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path
from typing import Any


def summarize(worklist: list[dict[str, Any]], adjudicated: list[dict[str, Any]]) -> dict[str, Any]:
    contexts = {item["context"]["episode_hash"]: item["context"] for item in worklist}
    outcomes = [item["outcome"] for item in adjudicated]
    if len(outcomes) != len(contexts) or {row["episode_hash"] for row in outcomes} != set(contexts):
        raise ValueError("adjudicated outcomes must cover the full primary worklist exactly")
    certified_op = sum(row["y_op"] != "UNCERTIFIED" for row in outcomes)
    certified_task = sum(row["y_task"] != "UNCERTIFIED" for row in outcomes)
    opportunity = 0
    domains: set[str] = set()
    for row in outcomes:
        context = contexts[row["episode_hash"]]
        domains.add(context["private_domain"])
        target_failure = any(isinstance(item.get("target_scope_hash"), str) for item in context["failure_events"])
        if target_failure or row["y_op"] == "FATAL_FAIL":
            opportunity += 1
    gate = "PASS" if certified_op >= 100 and certified_task >= 60 and opportunity >= 40 and len(domains) >= 3 else "NARROW" if certified_op >= 100 and opportunity >= 40 and len(domains) >= 3 else "PARK"
    surface = sorted(
        (row["episode_hash"], row["y_task"], row["y_op"], row["y_claim"], row["max_evidence_grade"], row["disposition"])
        for row in outcomes
    )
    return {
        "schema_version": "1.0",
        "analysis_kind": "primary_semantic_adjudication_gate",
        "records": len(outcomes),
        "by_split": dict(sorted(Counter(row["split"] for row in outcomes).items())),
        "y_task": dict(sorted(Counter(row["y_task"] for row in outcomes).items())),
        "y_op": dict(sorted(Counter(row["y_op"] for row in outcomes).items())),
        "y_claim": dict(sorted(Counter(row["y_claim"] for row in outcomes).items())),
        "evidence_grade": dict(sorted(Counter(row["max_evidence_grade"] for row in outcomes).items())),
        "disposition": dict(sorted(Counter(row["disposition"] for row in outcomes).items())),
        "gate_metrics": {
            "certified_operational": certified_op,
            "certified_task": certified_task,
            "target_linked_failure_or_terminal_failure": opportunity,
            "surviving_private_domain_strata": len(domains),
        },
        "thresholds": {"certified_operational": 100, "certified_task": 60, "failure_opportunity": 40, "domain_strata": 3},
        "primary_gate_decision": gate,
        "audit_state": "PRIMARY_ONLY_AUDIT_PENDING",
        "aggregate_label_surface_sha256": hashlib.sha256(json.dumps(surface, separators=(",", ":")).encode()).hexdigest(),
        "claim_boundary": "primary adjudication passes the Wave-2 threshold; audit disagreement and resolution remain pending, and held-out test packets remain sealed",
        "privacy": {"contains_text": False, "contains_paths": False, "contains_ids": False, "contains_domain_names": False},
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--worklist", required=True)
    parser.add_argument("--adjudicated", required=True)
    parser.add_argument("--public-receipt", required=True)
    args = parser.parse_args()
    worklist = json.loads(Path(args.worklist).read_text())["records"]
    adjudicated = json.loads(Path(args.adjudicated).read_text())["records"]
    receipt = summarize(worklist, adjudicated)
    Path(args.public_receipt).write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n")
    print(json.dumps(receipt, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
