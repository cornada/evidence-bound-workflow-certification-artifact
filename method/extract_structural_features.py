#!/usr/bin/env python3
"""Extract outcome-blind INC-12 model features, including sealed test structure.

The extractor deliberately ignores all text, tool inputs/results, people, domains,
paths, and semantic outcomes. Opaque hashes are retained only in the private table
for exact joins and freeze verification.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


RECEIPT_RANK = {"external_status": 1, "readback": 2, "verifier": 3, "build": 4, "test": 5}


def digest(value: Any) -> str:
    payload = json.dumps(value, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode()).hexdigest()


def nearest_human(node: str, parents: dict[str, str | None], human_nodes: set[str]) -> str | None:
    seen: set[str] = set()
    current: str | None = node
    while current and current not in seen:
        if current in human_nodes:
            return current
        seen.add(current)
        current = parents.get(current)
    return None


def node_depth(node: str, root: str, parents: dict[str, str | None]) -> int:
    seen: set[str] = set()
    current: str | None = node
    depth = 0
    while current and current not in seen:
        if current == root:
            return depth
        seen.add(current)
        current = parents.get(current)
        depth += 1
    return 0


def episode_rows(packet: dict[str, Any]) -> list[dict[str, Any]]:
    """Return structural candidate rows without accessing semantic payload fields."""
    events = packet["events"]
    parents: dict[str, str | None] = {
        row["record_node_hash"]: row.get("parent_node_hash")
        for row in packet.get("record_graph", [])
        if isinstance(row.get("record_node_hash"), str)
    }
    human_nodes: set[str] = set()
    for event in events:
        node = event.get("record_node_hash")
        if not isinstance(node, str):
            continue
        parents.setdefault(node, event.get("parent_node_hash"))
        if event.get("kind") == "human_request":
            human_nodes.add(node)

    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for event in events:
        node = event.get("record_node_hash")
        if isinstance(node, str):
            root = nearest_human(node, parents, human_nodes)
            if root:
                grouped[root].append(event)

    rows: list[dict[str, Any]] = []
    roots = sorted(grouped, key=lambda root: min(event["index"] for event in grouped[root]))
    for ordinal, root in enumerate(roots, start=1):
        segment = sorted(grouped[root], key=lambda event: event["index"])
        uses = [event for event in segment if event.get("kind") == "tool_use"]
        production = [event for event in uses if event.get("production") is True]
        if not production:
            continue
        results = [event for event in segment if event.get("kind") == "tool_result"]
        failures = [event for event in results if event.get("failed") is True]
        successful_results = [event for event in results if event.get("failed") is not True]
        receipts = [
            event
            for event in successful_results
            if isinstance(event.get("receipt_class"), str) and event.get("receipt_class") in RECEIPT_RANK
        ]

        receipts_by_target: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for event in receipts:
            target = event.get("target_scope_hash")
            if isinstance(target, str):
                receipts_by_target[target].append(event)
        recovered_failure_hashes: set[str] = set()
        for failure in failures:
            target = failure.get("target_scope_hash")
            event_hash = failure.get("event_hash")
            if not isinstance(target, str) or not isinstance(event_hash, str):
                continue
            if any(receipt["index"] > failure["index"] for receipt in receipts_by_target.get(target, [])):
                recovered_failure_hashes.add(event_hash)

        segment_nodes = {
            event["record_node_hash"]
            for event in segment
            if isinstance(event.get("record_node_hash"), str)
        }
        child_counts: Counter[str] = Counter()
        for node in segment_nodes:
            parent = parents.get(node)
            if parent in segment_nodes:
                child_counts[parent] += 1
        evidence = receipts + failures
        scoped = [event for event in evidence if isinstance(event.get("target_scope_hash"), str)]
        target_scopes = {event["target_scope_hash"] for event in scoped}
        receipt_rank = max((RECEIPT_RANK[event["receipt_class"]] for event in receipts), default=0)
        n_failures = len(failures)
        n_recovered = len(recovered_failure_hashes)
        max_depth = max(
            (node_depth(node, root, parents) for node in segment_nodes),
            default=0,
        )
        episode_hash = digest([packet["parent_session_hash"], root, ordinal])
        admissible = (
            len(uses) >= 1
            and bool(evidence)
            and bool(scoped)
        )
        features = {
            "log1p_tool_calls": math.log1p(len(uses)),
            "log1p_production_calls": math.log1p(len(production)),
            "log1p_receipts": math.log1p(len(receipts)),
            "log1p_failures": math.log1p(n_failures),
            "has_failure": int(n_failures > 0),
            "has_linked_recovery": int(n_recovered > 0),
            "log1p_unresolved_failures": math.log1p(max(0, n_failures - n_recovered)),
            "recovery_fraction": n_recovered / n_failures if n_failures else 0.0,
            "strongest_receipt_rank_scaled": receipt_rank / 5.0,
            "scoped_evidence_fraction": len(scoped) / len(evidence) if evidence else 0.0,
            "log1p_distinct_target_scopes": math.log1p(len(target_scopes)),
            "branching_present": int(any(count > 1 for count in child_counts.values())),
            "sidechain_present": int(any(event.get("sidechain") is True for event in segment)),
            "log1p_graph_depth": math.log1p(max_depth),
        }
        if not all(math.isfinite(float(value)) for value in features.values()):
            admissible = False
        rows.append(
            {
                "episode_hash": episode_hash,
                "parent_session_hash": packet["parent_session_hash"],
                "split": packet["split"],
                "audit_subset": bool(packet["audit_subset"]),
                "event_index_end": max(event["index"] for event in segment),
                "strongest_receipt_rank": receipt_rank,
                "n_tool_calls": len(uses),
                "n_tool_results": len(results),
                "n_successful_tool_results": len(successful_results),
                "n_failures": n_failures,
                "n_receipts": len(receipts),
                "n_linked_recoveries": n_recovered,
                "m2_admitted": admissible,
                "features": features,
            }
        )
    return rows


def primary(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[row["parent_session_hash"]].append(row)
    selected: list[dict[str, Any]] = []
    for parent_hash, candidates in grouped.items():
        with_receipt = [row for row in candidates if row["n_receipts"] > 0]
        pool = with_receipt or candidates
        selected.append(
            max(
                pool,
                key=lambda row: (
                    row["strongest_receipt_rank"],
                    row["event_index_end"],
                    row["episode_hash"],
                ),
            )
        )
    return sorted(selected, key=lambda row: (row["split"], row["parent_session_hash"]))


def load_frozen_hashes(path: Path) -> set[str]:
    payload = json.loads(path.read_text())
    return {row["episode_hash"] for row in payload["episodes"]}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--packet-root", required=True)
    parser.add_argument("--frozen-primary", required=True)
    parser.add_argument("--private-output", required=True)
    parser.add_argument("--public-receipt", required=True)
    args = parser.parse_args()

    root = Path(args.packet_root)
    by_split: dict[str, list[dict[str, Any]]] = {}
    for split, dirname in (("development", "development"), ("validation", "validation"), ("test", "sealed-test")):
        candidates: list[dict[str, Any]] = []
        for path in sorted((root / dirname).glob("*.json")):
            packet = json.loads(path.read_text())
            expected = split if split != "test" else "test"
            if packet["split"] != expected:
                raise RuntimeError(f"packet in wrong split directory: {path.name}")
            candidates.extend(episode_rows(packet))
        by_split[split] = primary(candidates)

    reproduced = {row["episode_hash"] for split in ("development", "validation") for row in by_split[split]}
    frozen = load_frozen_hashes(Path(args.frozen_primary))
    if reproduced != frozen:
        raise RuntimeError(
            f"frozen development/validation primary mismatch: missing={len(frozen-reproduced)} extra={len(reproduced-frozen)}"
        )
    rows = by_split["development"] + by_split["validation"] + by_split["test"]
    if len(rows) != 150 or len(by_split["test"]) != 30:
        raise RuntimeError("expected exact 90/30/30 primary feature table")

    private_payload = {
        "schema_version": "1.0",
        "state": "STRUCTURE_ONLY_TEST_LABELS_SEALED",
        "feature_names": sorted(rows[0]["features"]),
        "records": rows,
    }
    private_path = Path(args.private_output)
    private_path.parent.mkdir(parents=True, exist_ok=True)
    private_path.write_text(json.dumps(private_payload, indent=2, sort_keys=True) + "\n")

    counts = Counter(row["split"] for row in rows)
    admitted = Counter(row["split"] for row in rows if row["m2_admitted"])
    feature_surface = [
        {
            "split": row["split"],
            "audit_subset": row["audit_subset"],
            "n_tool_calls": row["n_tool_calls"],
            "n_tool_results": row["n_tool_results"],
            "n_successful_tool_results": row["n_successful_tool_results"],
            "n_failures": row["n_failures"],
            "n_receipts": row["n_receipts"],
            "n_linked_recoveries": row["n_linked_recoveries"],
            "m2_admitted": row["m2_admitted"],
            "features": row["features"],
        }
        for row in rows
    ]
    public = {
        "schema_version": "1.0",
        "analysis_kind": "outcome_blind_structural_feature_freeze",
        "state": "TEST_LABELS_SEALED",
        "records": len(rows),
        "by_split": dict(sorted(counts.items())),
        "m2_admitted_by_split": dict(sorted(admitted.items())),
        "frozen_dev_val_primary_exactly_reproduced": True,
        "feature_names": private_payload["feature_names"],
        "aggregate_feature_surface_sha256": digest(feature_surface),
        "private_feature_table_sha256": hashlib.sha256(private_path.read_bytes()).hexdigest(),
        "claim_boundary": "structure-only post-run features; no text, result content, outcome, person, domain, model, vendor, path, or raw identifier in this receipt",
        "privacy": {"contains_text": False, "contains_paths": False, "contains_ids": False},
    }
    Path(args.public_receipt).write_text(json.dumps(public, indent=2, sort_keys=True) + "\n")
    print(json.dumps(public, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
