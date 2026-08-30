#!/usr/bin/env python3
"""Resolve compact private semantic decisions into schema-valid outcomes."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from verify_outcome import validate


def evidence_hash(context: dict[str, Any], ref: str) -> str:
    kinds = {
        "R": "receipt_events",
        "F": "failure_events",
        "H": "later_human_context",
        "P": "production_event_hashes",
    }
    prefix, raw_index = ref[0], ref[1:]
    if prefix not in kinds or not raw_index.isdigit():
        raise ValueError(f"invalid evidence ref: {ref}")
    index = int(raw_index)
    value = context[kinds[prefix]][index]
    return value if prefix == "P" else value["event_hash"]


def apply(worklist: list[dict[str, Any]], decisions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    resolved = []
    seen: set[int] = set()
    for decision in decisions:
        index = decision["index"]
        if index in seen:
            raise ValueError(f"duplicate decision index: {index}")
        seen.add(index)
        item = worklist[index]
        context = item["context"]
        if not context["episode_hash"].startswith(decision["episode_prefix"]):
            raise ValueError(f"episode prefix mismatch at index {index}")
        outcome = dict(item["outcome"])
        for field in ("disposition", "y_task", "y_op", "y_claim", "max_evidence_grade", "recovery_linked"):
            outcome[field] = decision[field]
        outcome["evidence_event_hashes"] = list(dict.fromkeys(evidence_hash(context, ref) for ref in decision["evidence_refs"]))
        outcome["adjudication_status"] = "PRIMARY"
        errors = validate(outcome)
        if errors:
            raise ValueError(f"invalid decision {index}: {errors}")
        resolved.append({"outcome": outcome, "adjudicator_note": decision["note"]})
    return resolved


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


if __name__ == "__main__":
    main()
