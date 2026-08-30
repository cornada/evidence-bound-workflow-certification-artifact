#!/usr/bin/env python3
"""Outcome-blind selection of one primary episode per parent session."""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


RECEIPT_RANK = {"external_status": 1, "readback": 2, "verifier": 3, "build": 4, "test": 5}


def rank(candidate: dict[str, Any]) -> tuple[int, int, str]:
    strength = max((RECEIPT_RANK.get(item["receipt_class"], 0) for item in candidate["receipt_events"]), default=0)
    return strength, int(candidate["event_index_end"]), candidate["episode_hash"]


def select(candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for candidate in candidates:
        grouped[candidate["parent_session_hash"]].append(candidate)
    selected = []
    for parent_hash, rows in grouped.items():
        with_receipt = [row for row in rows if row["receipt_events"]]
        pool = with_receipt or rows
        chosen = max(pool, key=rank)
        selected.append(chosen)
    return sorted(selected, key=lambda row: (row["split"], row["person"], row["parent_session_hash"]))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--candidates", required=True)
    parser.add_argument("--private-output", required=True)
    parser.add_argument("--public-receipt", required=True)
    args = parser.parse_args()
    candidates = json.loads(Path(args.candidates).read_text())["episodes"]
    primary = select(candidates)
    Path(args.private_output).write_text(json.dumps({"schema_version": "1.0", "episodes": primary}, indent=2, ensure_ascii=False, sort_keys=True) + "\n")
    people = Counter(row["person"] for row in primary)
    splits = Counter(row["split"] for row in primary)
    receipt_classes: Counter[str] = Counter()
    for row in primary:
        strongest = max((item["receipt_class"] for item in row["receipt_events"]), key=lambda value: RECEIPT_RANK[value], default="none")
        receipt_classes[strongest] += 1
    structure = [
        {
            "episode_hash": row["episode_hash"],
            "parent_session_hash": row["parent_session_hash"],
            "person": row["person"],
            "split": row["split"],
            "rank": rank(row)[:2],
        }
        for row in primary
    ]
    public = {
        "schema_version": "1.0",
        "analysis_kind": "outcome_blind_primary_episode_selection",
        "input_candidates": len(candidates),
        "primary_episodes": len(primary),
        "by_person": dict(sorted(people.items())),
        "by_split": dict(sorted(splits.items())),
        "strongest_receipt_class": dict(sorted(receipt_classes.items())),
        "selection_rule": "one per parent; max receipt rank test>build>verifier>readback>external_status; tie latest event; final tie episode hash",
        "aggregate_selection_sha256": hashlib.sha256(json.dumps(structure, sort_keys=True, separators=(",", ":")).encode()).hexdigest(),
        "claim_boundary": "selection uses receipt class and event position only; no text, result sign, or semantic outcome inspected",
        "privacy": {"contains_text": False, "contains_paths": False, "contains_ids": False, "private_selection_outside_repository": True},
    }
    Path(args.public_receipt).write_text(json.dumps(public, indent=2, sort_keys=True) + "\n")
    print(json.dumps(public, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
