#!/usr/bin/env python3
"""Build private request/evidence packets for the frozen local validation cohort."""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path
from typing import Any

from build_adjudication_packets import (
    EXECS,
    MUTATIONS,
    bounded,
    canonical_hash,
    external_side_effect,
    input_path,
    message_text,
    parse as parse_claude,
    receipt_class,
)
from collect_local_validation_snapshot import ERROR_RE, parse_json


def normalize_args(name: str, value: Any) -> dict[str, Any]:
    args = parse_json(value)
    if name in EXECS and "raw" in args and isinstance(args["raw"], str):
        args["cmd"] = args["raw"]
    return args


def parse_codex(path: Path, parent: dict[str, Any], audit_subset: bool) -> dict[str, Any]:
    events: list[dict[str, Any]] = []
    graph: list[dict[str, Any]] = []
    uses: dict[str, dict[str, Any]] = {}
    mutated: set[str] = set()
    counters: Counter[str] = Counter()
    previous_node: str | None = None

    def add(kind: str, payload: dict[str, Any]) -> dict[str, Any]:
        core = {"index": len(events), "kind": kind, **payload}
        core["event_hash"] = canonical_hash(core)
        events.append(core)
        counters[kind] += 1
        return core

    with path.open(errors="replace") as handle:
        for line_number, line in enumerate(handle, start=1):
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                counters["invalid_json_lines"] += 1
                continue
            node = canonical_hash([parent["session_hash"], "line", line_number])
            graph_fields = {
                "record_node_hash": node,
                "parent_node_hash": previous_node,
                "sidechain": False,
            }
            graph.append({**graph_fields, "line": line_number, "record_type": str(row.get("type", "unknown"))})
            previous_node = node
            payload = row.get("payload")
            if not isinstance(payload, dict):
                continue
            timestamp = row.get("timestamp")
            ptype = payload.get("type")
            if row.get("type") == "event_msg" and ptype == "user_message":
                text = str(payload.get("message", "")).strip()
                if text:
                    add("human_request", {"line": line_number, "timestamp": timestamp, "text": bounded(text), **graph_fields})
                continue
            if row.get("type") != "response_item":
                continue
            if ptype == "message":
                text = message_text(payload.get("content")).strip()
                if payload.get("role") == "assistant" and text:
                    add("assistant_text", {"line": line_number, "timestamp": timestamp, "text": bounded(text), **graph_fields})
            elif ptype in {"function_call", "custom_tool_call"}:
                identifier = payload.get("call_id") or payload.get("id")
                name = str(payload.get("name", ""))
                tool_input = normalize_args(name, payload.get("arguments", payload.get("input")))
                scope_hash = canonical_hash({
                    "tool": name,
                    "path": input_path(tool_input),
                    "workdir": tool_input.get("workdir"),
                    "command_family": str(tool_input.get("cmd", tool_input.get("command", ""))).strip().split(maxsplit=1)[0]
                    if str(tool_input.get("cmd", tool_input.get("command", ""))).strip()
                    else "unknown",
                })
                production = name in MUTATIONS or external_side_effect(name)
                if name in EXECS and "apply_patch" in str(tool_input.get("cmd", "")):
                    production = True
                use_event = add(
                    "tool_use",
                    {
                        "line": line_number,
                        "timestamp": timestamp,
                        "name": name,
                        "input": bounded(tool_input),
                        "production": production,
                        "target_scope_hash": scope_hash,
                        **graph_fields,
                    },
                )
                if isinstance(identifier, str):
                    uses[identifier] = {
                        "name": name,
                        "input": tool_input,
                        "event_hash": use_event["event_hash"],
                        "target_scope_hash": scope_hash,
                    }
            elif ptype in {"function_call_output", "custom_tool_call_output"}:
                identifier = payload.get("call_id")
                use = uses.get(identifier, {}) if isinstance(identifier, str) else {}
                name = str(use.get("name", "unknown"))
                tool_input = use.get("input", {}) if isinstance(use.get("input"), dict) else {}
                output = payload.get("output", "")
                raw_output = output if isinstance(output, str) else json.dumps(output, ensure_ascii=False)
                failed = bool(ERROR_RE.search(raw_output))
                klass = None if failed else receipt_class(name, tool_input, mutated)
                add(
                    "tool_result",
                    {
                        "line": line_number,
                        "timestamp": timestamp,
                        "name": name,
                        "failed": failed,
                        "receipt_class": klass,
                        "content": bounded(output),
                        "linked_use_event_hash": use.get("event_hash"),
                        "target_scope_hash": use.get("target_scope_hash"),
                        **graph_fields,
                    },
                )
                if not failed and name in MUTATIONS:
                    target = input_path(tool_input)
                    if target:
                        mutated.add(target)

    event_digest = canonical_hash(
        {
            "record_graph": graph,
            "events": [
                {key: value for key, value in event.items() if key not in {"text", "input", "content"}}
                for event in events
            ],
        }
    )
    return {
        "schema_version": "1.0",
        "parent_session_hash": parent["session_hash"],
        "person": "Codex",
        "private_domain": "local_contemporary",
        "split": "external",
        "audit_subset": audit_subset,
        "source_sha256": parent["source_sha256"],
        "event_structure_sha256": event_digest,
        "record_graph": graph,
        "events": events,
        "counts": dict(sorted(counters.items())),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--private-packets", required=True)
    parser.add_argument("--public-receipt", required=True)
    args = parser.parse_args()

    manifest_path = Path(args.manifest)
    manifest = json.loads(manifest_path.read_text())
    if manifest.get("state") != "RAW_PRIVATE_SNAPSHOT_FROZEN_OUTCOMES_UNOPENED":
        raise RuntimeError("local raw snapshot is not in the required sealed state")
    records = manifest["records"]
    audit_order = sorted(
        records,
        key=lambda row: hashlib.sha256((row["session_hash"] + "::local-audit-v1").encode()).hexdigest(),
    )
    audit_n = round(len(records) * 0.20)
    audit_set = {row["session_hash"] for row in audit_order[:audit_n]}
    packet_root = Path(args.private_packets)
    packet_root.mkdir(parents=True, exist_ok=True)
    counts: Counter[str] = Counter()
    aggregate = hashlib.sha256()
    for row in records:
        audit = row["session_hash"] in audit_set
        source = Path(row["private_copy"])
        if row["harness"] == "claude":
            parent = {
                "session_hash": row["session_hash"],
                "person": "Claude",
                "domain_private": "local_contemporary",
                "source_sha256": row["source_sha256"],
            }
            packet = parse_claude(source, parent, "external", audit)
        elif row["harness"] == "codex":
            packet = parse_codex(source, row, audit)
        else:
            raise RuntimeError(f"unknown harness {row['harness']}")
        target = packet_root / f"{row['session_hash']}.json"
        target.write_text(json.dumps(packet, indent=2, ensure_ascii=False, sort_keys=True) + "\n")
        counts[f"{row['harness']}_packets"] += 1
        counts["audit_subset"] += int(audit)
        counts["human_requests"] += packet["counts"].get("human_request", 0)
        counts["tool_uses"] += packet["counts"].get("tool_use", 0)
        counts["tool_results"] += packet["counts"].get("tool_result", 0)
        aggregate.update(f"{row['harness']}\t{audit}\t{packet['event_structure_sha256']}\n".encode())

    receipt = {
        "schema_version": "1.0",
        "analysis_kind": "local_source_external_private_packet_freeze",
        "state": "PACKETS_FROZEN_SEMANTIC_OUTCOMES_UNOPENED",
        "packets": len(records),
        "counts": dict(sorted(counts.items())),
        "aggregate_event_structure_sha256": aggregate.hexdigest(),
        "private_manifest_sha256": hashlib.sha256(manifest_path.read_bytes()).hexdigest(),
        "claim_boundary": "private bounded evidence packets only; no semantic task or operational label has been adjudicated",
        "privacy": {"contains_text": False, "contains_paths": False, "contains_ids": False},
    }
    Path(args.public_receipt).write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n")
    print(json.dumps(receipt, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
