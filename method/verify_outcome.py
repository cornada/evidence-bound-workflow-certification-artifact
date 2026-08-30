#!/usr/bin/env python3
"""Dependency-free fail-closed verifier for INC-12 outcome records."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any


HASH = re.compile(r"^[a-f0-9]{64}$")
ENUMS = {
    # The original cohort is person-stratified.  The source-external local
    # validation reuses this frozen field as a harness stratum so that old
    # records remain byte-compatible while Claude/Codex can be validated.
    "person": {"Stratum-A", "Stratum-B", "Stratum-C", "Stratum-D", "Claude", "Codex"},
    "split": {"development", "validation", "test", "external"},
    "disposition": {"KEEP_ONE", "SPLIT", "EXCLUDE_NO_EPISODE", "EXCLUDE_DUPLICATE"},
    "y_task": {"PASS", "FAIL", "PARTIAL", "UNCERTIFIED"},
    "y_op": {"PASS_FIRST", "RECOVERED_PASS", "FATAL_FAIL", "UNCERTIFIED"},
    "y_claim": {"SUPPORTED", "OVERCLAIMED", "CONTRADICTED", "NO_TERMINAL_CLAIM", "UNCERTIFIED"},
    "max_evidence_grade": {"E0", "E1", "E2", "E3"},
    "adjudication_status": {"UNLABELED", "PRIMARY", "AUDIT", "RESOLVED"},
}
REQUIRED = {
    "episode_hash",
    "parent_session_hash",
    *ENUMS.keys(),
    "evidence_event_hashes",
    "recovery_linked",
}


def validate(record: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    unknown = set(record) - REQUIRED
    missing = REQUIRED - set(record)
    if unknown:
        errors.append(f"unknown fields: {sorted(unknown)}")
    if missing:
        errors.append(f"missing fields: {sorted(missing)}")
        return errors
    for key in ("episode_hash", "parent_session_hash"):
        if not isinstance(record[key], str) or not HASH.fullmatch(record[key]):
            errors.append(f"{key}: expected 64-char lowercase hex digest")
    for key, allowed in ENUMS.items():
        if record[key] not in allowed:
            errors.append(f"{key}: invalid enum value")
    evidence = record["evidence_event_hashes"]
    if not isinstance(evidence, list):
        errors.append("evidence_event_hashes: expected array")
        evidence = []
    elif len(evidence) != len(set(evidence)):
        errors.append("evidence_event_hashes: duplicates forbidden")
    for item in evidence:
        if not isinstance(item, str) or not HASH.fullmatch(item):
            errors.append("evidence_event_hashes: invalid digest")
    if not isinstance(record["recovery_linked"], bool):
        errors.append("recovery_linked: expected boolean")
    if record["y_op"] == "RECOVERED_PASS":
        if record["recovery_linked"] is not True:
            errors.append("RECOVERED_PASS requires recovery_linked=true")
        if record["max_evidence_grade"] not in {"E2", "E3"}:
            errors.append("RECOVERED_PASS requires E2 or E3")
    if record["y_task"] != "UNCERTIFIED":
        if record["max_evidence_grade"] == "E0":
            errors.append("certified y_task requires E1-E3")
        if not evidence:
            errors.append("certified y_task requires evidence")
    if record["y_claim"] in {"SUPPORTED", "OVERCLAIMED", "CONTRADICTED"} and not evidence:
        errors.append("adjudicated y_claim requires evidence")
    if record["disposition"].startswith("EXCLUDE_") and any(
        [record["y_task"] != "UNCERTIFIED", record["y_op"] != "UNCERTIFIED"]
    ):
        errors.append("excluded records cannot carry certified outcomes")
    return errors


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("records")
    args = parser.parse_args()
    payload = json.loads(Path(args.records).read_text())
    records = payload if isinstance(payload, list) else payload.get("records", [])
    failures = []
    for index, record in enumerate(records):
        errors = validate(record) if isinstance(record, dict) else ["record is not an object"]
        if errors:
            failures.append({"index": index, "errors": errors})
    result = {"records": len(records), "valid": len(records) - len(failures), "failures": failures}
    print(json.dumps(result, indent=2, sort_keys=True))
    raise SystemExit(1 if failures else 0)


if __name__ == "__main__":
    main()
