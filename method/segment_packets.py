#!/usr/bin/env python3
"""Reconstruct request-rooted workflow episode candidates from private packets.

Only development and validation packets are accepted. The sealed-test directory
is never traversed. Output candidates remain private; public output is aggregate.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


def digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


def nearest_human(node: str, parents: dict[str, str | None], human_nodes: set[str]) -> str | None:
    seen: set[str] = set()
    current: str | None = node
    while current and current not in seen:
        if current in human_nodes:
            return current
        seen.add(current)
        current = parents.get(current)
    return None


def ancestry_intersects(node: str | None, parents: dict[str, str | None], targets: set[str]) -> bool:
    """Return whether a parent chain reaches any record in the preceding episode."""
    seen: set[str] = set()
    current = node
    while current and current not in seen:
        if current in targets:
            return True
        seen.add(current)
        current = parents.get(current)
    return False


def reconstruct(packet: dict[str, Any]) -> list[dict[str, Any]]:
    events = packet["events"]
    parents: dict[str, str | None] = {
        node["record_node_hash"]: node.get("parent_node_hash")
        for node in packet.get("record_graph", [])
        if isinstance(node.get("record_node_hash"), str)
    }
    human_events: dict[str, dict[str, Any]] = {}
    for event in events:
        node = event.get("record_node_hash")
        if not isinstance(node, str):
            continue
        parents.setdefault(node, event.get("parent_node_hash"))
        if event["kind"] == "human_request":
            human_events[node] = event
    human_nodes = set(human_events)
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for event in events:
        node = event.get("record_node_hash")
        if not isinstance(node, str):
            continue
        root = nearest_human(node, parents, human_nodes)
        if root:
            grouped[root].append(event)

    candidates: list[dict[str, Any]] = []
    ordered_roots = sorted(grouped, key=lambda root: min(event["index"] for event in grouped[root]))
    for ordinal, root in enumerate(ordered_roots, start=1):
        segment = sorted(grouped[root], key=lambda event: event["index"])
        uses = [event for event in segment if event["kind"] == "tool_use"]
        results = [event for event in segment if event["kind"] == "tool_result"]
        production = [event for event in uses if event.get("production")]
        receipts = [event for event in results if event.get("receipt_class") and not event.get("failed")]
        failures = [event for event in results if event.get("failed")]
        if not production:
            continue
        receipt_by_target: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for event in receipts:
            target = event.get("target_scope_hash")
            if isinstance(target, str):
                receipt_by_target[target].append(event)
        linked_recoveries: list[dict[str, str]] = []
        for failure in failures:
            target = failure.get("target_scope_hash")
            if not isinstance(target, str):
                continue
            later = [event for event in receipt_by_target.get(target, []) if event["index"] > failure["index"]]
            if later:
                linked_recoveries.append({"failure_event_hash": failure["event_hash"], "success_event_hash": later[0]["event_hash"], "target_scope_hash": target})

        if receipts and linked_recoveries:
            op_suggestion = "RECOVERED_PASS"
        elif receipts:
            op_suggestion = "PASS_FIRST"
        elif failures:
            op_suggestion = "FATAL_FAIL_CANDIDATE"
        else:
            op_suggestion = "UNCERTIFIED"
        request = human_events[root]
        assistant_text = [event for event in segment if event["kind"] == "assistant_text"]
        segment_nodes = {event["record_node_hash"] for event in segment}
        later_humans = sorted(
            (event for node, event in human_events.items() if event["index"] > max(item["index"] for item in segment)),
            key=lambda event: event["index"],
        )[:2]
        episode_hash = digest([packet["parent_session_hash"], root, ordinal])
        candidates.append(
            {
                "schema_version": "1.0",
                "episode_hash": episode_hash,
                "parent_session_hash": packet["parent_session_hash"],
                "person": packet["person"],
                "private_domain": packet["private_domain"],
                "split": packet["split"],
                "audit_subset": packet["audit_subset"],
                "request_event_hash": request["event_hash"],
                "request_text": request["text"],
                "event_index_start": min(event["index"] for event in segment),
                "event_index_end": max(event["index"] for event in segment),
                "production_event_hashes": [event["event_hash"] for event in production],
                "receipt_events": [
                    {"event_hash": event["event_hash"], "receipt_class": event["receipt_class"], "target_scope_hash": event.get("target_scope_hash"), "content": event["content"], "index": event["index"]}
                    for event in receipts
                ],
                "failure_events": [
                    {"event_hash": event["event_hash"], "target_scope_hash": event.get("target_scope_hash"), "content": event["content"], "index": event["index"]}
                    for event in failures
                ],
                "linked_recoveries": linked_recoveries,
                "terminal_assistant_text": assistant_text[-1]["text"] if assistant_text else None,
                "later_human_context": [
                    {
                        "event_hash": event["event_hash"],
                        "index": event["index"],
                        "branch_continuation": ancestry_intersects(event.get("parent_node_hash"), parents, segment_nodes),
                        "text": event["text"],
                    }
                    for event in later_humans
                ],
                "operational_label_suggestion": op_suggestion,
                "requires_semantic_adjudication": True,
            }
        )
    return candidates


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--packet-root", required=True)
    parser.add_argument("--private-output", required=True)
    parser.add_argument("--public-receipt", required=True)
    args = parser.parse_args()
    root = Path(args.packet_root)
    if (root / "sealed-test").exists():
        sealed_count = len(list((root / "sealed-test").glob("*.json")))
    else:
        sealed_count = 0
    candidates: list[dict[str, Any]] = []
    session_counts: Counter[str] = Counter()
    for split in ("development", "validation"):
        for path in sorted((root / split).glob("*.json")):
            packet = json.loads(path.read_text())
            if packet["split"] != split:
                raise RuntimeError("packet in wrong split directory")
            episodes = reconstruct(packet)
            candidates.extend(episodes)
            session_counts[packet["parent_session_hash"]] = len(episodes)
    private_path = Path(args.private_output)
    private_path.parent.mkdir(parents=True, exist_ok=True)
    private_path.write_text(json.dumps({"schema_version": "1.0", "episodes": candidates}, indent=2, ensure_ascii=False, sort_keys=True) + "\n")

    labels = Counter(candidate["operational_label_suggestion"] for candidate in candidates)
    people = Counter(candidate["person"] for candidate in candidates)
    splits = Counter(candidate["split"] for candidate in candidates)
    structure_digest = digest(
        [
            {key: value for key, value in candidate.items() if key not in {"request_text", "receipt_events", "failure_events", "terminal_assistant_text", "later_human_context"}}
            for candidate in candidates
        ]
    )
    later_context = sum(bool(candidate["later_human_context"]) for candidate in candidates)
    branch_context = sum(
        any(item["branch_continuation"] for item in candidate["later_human_context"])
        for candidate in candidates
    )
    public = {
        "schema_version": "1.0",
        "analysis_kind": "request_rooted_episode_candidate_reconstruction",
        "source_packets": sum(1 for _ in (root / "development").glob("*.json")) + sum(1 for _ in (root / "validation").glob("*.json")),
        "sealed_test_packets_not_traversed": sealed_count,
        "candidate_episodes": len(candidates),
        "sessions_with_zero_candidates": sum(1 for count in session_counts.values() if count == 0),
        "sessions_with_multiple_candidates": sum(1 for count in session_counts.values() if count > 1),
        "max_candidates_per_session": max(session_counts.values(), default=0),
        "by_person": dict(sorted(people.items())),
        "by_split": dict(sorted(splits.items())),
        "operational_suggestions": dict(sorted(labels.items())),
        "episodes_with_later_human_context": later_context,
        "episodes_with_branch_continuation_context": branch_context,
        "aggregate_candidate_structure_sha256": structure_digest,
        "claim_boundary": "structural episode candidates and operational suggestions only; no task or claim/evidence label is certified",
        "privacy": {"contains_text": False, "contains_paths": False, "contains_ids": False, "private_candidates_outside_repository": True},
    }
    Path(args.public_receipt).write_text(json.dumps(public, indent=2, sort_keys=True) + "\n")
    print(json.dumps(public, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
