#!/usr/bin/env python3
"""Create a private, fail-closed primary-adjudication worklist.

The script never upgrades semantic task or claim outcomes. It carries forward
only structurally linked operational receipts; a human adjudicator must inspect
the private context before changing UNLABELED/UNCERTIFIED fields.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path
from typing import Any


def operational_draft(episode: dict[str, Any]) -> tuple[str, list[str], bool]:
    suggestion = episode["operational_label_suggestion"]
    receipt_hashes = [item["event_hash"] for item in episode["receipt_events"]]
    failure_hashes = [item["event_hash"] for item in episode["failure_events"]]
    if suggestion == "PASS_FIRST" and receipt_hashes:
        return "PASS_FIRST", receipt_hashes, False
    if suggestion == "RECOVERED_PASS" and episode["linked_recoveries"]:
        linked = []
        for link in episode["linked_recoveries"]:
            linked.extend([link["failure_event_hash"], link["success_event_hash"]])
        return "RECOVERED_PASS", list(dict.fromkeys(linked)), True
    return "UNCERTIFIED", list(dict.fromkeys(failure_hashes + receipt_hashes)), False


def make_worklist(episodes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    worklist = []
    for episode in episodes:
        y_op, evidence, recovery = operational_draft(episode)
        terminal = episode.get("terminal_assistant_text")
        outcome = {
            "episode_hash": episode["episode_hash"],
            "parent_session_hash": episode["parent_session_hash"],
            "person": episode["person"],
            "split": episode["split"],
            "disposition": "KEEP_ONE",
            "y_task": "UNCERTIFIED",
            "y_op": y_op,
            "y_claim": "UNCERTIFIED" if terminal else "NO_TERMINAL_CLAIM",
            "max_evidence_grade": "E2" if evidence else "E0",
            "evidence_event_hashes": evidence,
            "recovery_linked": recovery,
            "adjudication_status": "UNLABELED",
        }
        worklist.append({"context": episode, "outcome": outcome, "adjudicator_note": None})
    return worklist


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--primary", required=True)
    parser.add_argument("--private-output", required=True)
    parser.add_argument("--public-receipt", required=True)
    args = parser.parse_args()
    episodes = json.loads(Path(args.primary).read_text())["episodes"]
    worklist = make_worklist(episodes)
    private = {"schema_version": "1.0", "state": "PRIMARY_ADJUDICATION_PENDING", "records": worklist}
    Path(args.private_output).write_text(json.dumps(private, indent=2, ensure_ascii=False, sort_keys=True) + "\n")
    outcomes = [item["outcome"] for item in worklist]
    surface = [
        {
            "episode_hash": row["episode_hash"],
            "split": row["split"],
            "person": row["person"],
            "y_op": row["y_op"],
            "recovery_linked": row["recovery_linked"],
            "evidence_count": len(row["evidence_event_hashes"]),
        }
        for row in outcomes
    ]
    receipt = {
        "schema_version": "1.0",
        "analysis_kind": "fail_closed_primary_adjudication_draft",
        "records": len(outcomes),
        "by_split": dict(sorted(Counter(row["split"] for row in outcomes).items())),
        "operational_drafts": dict(sorted(Counter(row["y_op"] for row in outcomes).items())),
        "semantic_task_labels": {"UNCERTIFIED": len(outcomes)},
        "adjudication_state": "UNLABELED",
        "aggregate_draft_surface_sha256": hashlib.sha256(json.dumps(surface, sort_keys=True, separators=(",", ":")).encode()).hexdigest(),
        "claim_boundary": "operational drafts carry structural receipts only; no semantic task or terminal-claim outcome has been adjudicated",
        "privacy": {"contains_text": False, "contains_paths": False, "contains_ids": False, "private_worklist_outside_repository": True},
    }
    Path(args.public_receipt).write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n")
    print(json.dumps(receipt, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
