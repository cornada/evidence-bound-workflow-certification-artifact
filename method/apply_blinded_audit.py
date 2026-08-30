#!/usr/bin/env python3
"""Resolve blinded audit decisions into schema-valid AUDIT outcomes."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from apply_primary_decisions import evidence_hash
from verify_outcome import validate


def apply(audit_worklist: list[dict[str, Any]], decisions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_index = {row["audit_index"]: row["context"] for row in audit_worklist}
    if len(by_index) != len(audit_worklist):
        raise ValueError("duplicate audit index")
    seen: set[int] = set()
    resolved = []
    for decision in decisions:
        index = decision["audit_index"]
        if index in seen:
            raise ValueError(f"duplicate decision index: {index}")
        seen.add(index)
        context = by_index[index]
        if not context["episode_hash"].startswith(decision["episode_prefix"]):
            raise ValueError(f"episode prefix mismatch at audit index {index}")
        outcome = {
            "episode_hash": context["episode_hash"],
            "parent_session_hash": context["parent_session_hash"],
            "person": context["person"],
            "split": context["split"],
            "disposition": decision["disposition"],
            "y_task": decision["y_task"],
            "y_op": decision["y_op"],
            "y_claim": decision["y_claim"],
            "max_evidence_grade": decision["max_evidence_grade"],
            "evidence_event_hashes": list(dict.fromkeys(evidence_hash(context, ref) for ref in decision["evidence_refs"])),
            "recovery_linked": decision["recovery_linked"],
            "adjudication_status": "AUDIT",
        }
        errors = validate(outcome)
        if errors:
            raise ValueError(f"invalid audit decision {index}: {errors}")
        resolved.append({"outcome": outcome, "adjudicator_note": decision["note"]})
    return sorted(resolved, key=lambda row: row["outcome"]["episode_hash"])


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--worklist", required=True)
    parser.add_argument("--decisions", required=True)
    parser.add_argument("--private-output", required=True)
    args = parser.parse_args()
    worklist = json.loads(Path(args.worklist).read_text())["records"]
    decisions = json.loads(Path(args.decisions).read_text())["records"]
    resolved = apply(worklist, decisions)
    Path(args.private_output).write_text(json.dumps({"schema_version": "1.0", "records": resolved}, indent=2, ensure_ascii=False, sort_keys=True) + "\n")
    print(json.dumps({"resolved": len(resolved), "remaining": len(worklist) - len(resolved)}, sort_keys=True))


if __name__ == "__main__": main()
