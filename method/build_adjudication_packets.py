#!/usr/bin/env python3
"""Build private bounded adjudication packets from the frozen INC-12 cohort.

Public output contains aggregate structure only. Private packets preserve bounded
evidence excerpts and event hashes for semantic adjudication. Test packets are
written to a distinct sealed directory and must not be opened before prediction
freeze.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any


MAX_TEXT = 6000
TEST_RE = re.compile(r"(?:pytest|python\s+-m\s+pytest|npm\s+(?:run\s+)?test|pnpm\s+(?:run\s+)?test|yarn\s+test|go\s+test|cargo\s+test|swift\s+test|mvn\s+test|gradle\s+test|ctest|rspec)", re.I)
BUILD_RE = re.compile(r"(?:npm\s+(?:run\s+)?build|pnpm\s+(?:run\s+)?build|yarn\s+build|cargo\s+build|go\s+build|mvn\s+package|gradle\s+build|cmake\s+--build|latexmk|pdflatex|xelatex|lualatex)", re.I)
VERIFY_RE = re.compile(r"(?:verify|verification|check(?:sum)?|lint|typecheck|mypy|ruff|eslint|shellcheck|sha256sum|shasum)", re.I)
MUTATIONS = {"Edit", "Write", "NotebookEdit", "apply_patch"}
READS = {"Read", "view_image"}
EXECS = {"Bash", "exec", "exec_command"}


def canonical_hash(value: Any) -> str:
    payload = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    return hashlib.sha256(payload).hexdigest()


def bounded(value: Any) -> dict[str, Any]:
    if isinstance(value, str):
        raw = value
    else:
        raw = json.dumps(value, ensure_ascii=False, sort_keys=True)
    digest = hashlib.sha256(raw.encode(errors="replace")).hexdigest()
    if len(raw) <= MAX_TEXT:
        excerpt = raw
        truncated = False
    else:
        half = MAX_TEXT // 2
        excerpt = raw[:half] + "\n…[PRIVATE EXCERPT TRUNCATED]…\n" + raw[-half:]
        truncated = True
    return {"excerpt": excerpt, "full_text_sha256": digest, "full_chars": len(raw), "truncated": truncated}


def message_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return ""
    chunks: list[str] = []
    for block in content:
        if isinstance(block, str):
            chunks.append(block)
        elif isinstance(block, dict) and block.get("type") in {"text", "input_text", "output_text"}:
            text = block.get("text")
            if isinstance(text, str):
                chunks.append(text)
    return "\n".join(chunks)


def is_native_human(record: dict[str, Any]) -> bool:
    if record.get("type") != "user":
        return False
    message = record.get("message")
    if not isinstance(message, dict) or message.get("role") != "user":
        return False
    content = message.get("content")
    if isinstance(content, list) and content and all(
        isinstance(block, dict) and block.get("type") == "tool_result" for block in content
    ):
        return False
    return bool(message_text(content).strip())


def split_quotas(count: int) -> tuple[int, int, int]:
    development = round(count * 0.60)
    validation = round(count * 0.20)
    test = count - development - validation
    return development, validation, test


def assignments(selected: list[dict[str, Any]]) -> tuple[dict[str, str], set[str]]:
    by_person: dict[str, list[dict[str, Any]]] = {}
    for row in selected:
        by_person.setdefault(row["person"], []).append(row)
    split_map: dict[str, str] = {}
    for rows in by_person.values():
        ordered = sorted(rows, key=lambda row: row["session_hash"])
        n_dev, n_val, _ = split_quotas(len(ordered))
        for index, row in enumerate(ordered):
            split_map[row["session_hash"]] = "development" if index < n_dev else "validation" if index < n_dev + n_val else "test"
    audit_order = sorted(
        selected,
        key=lambda row: hashlib.sha256((row["session_hash"] + "::audit-v1").encode()).hexdigest(),
    )
    audit_set = {row["session_hash"] for row in audit_order[: round(len(selected) * 0.20)]}
    return split_map, audit_set


def external_side_effect(name: str) -> bool:
    lower = name.lower()
    internal = any(token in lower for token in ("update_plan", "update_goal", "create_goal", "todowrite", "toolsearch", "skill", "memory", "anima", "notify"))
    action = any(token in lower for token in ("send", "create", "update", "publish", "deploy", "upload", "submit"))
    readonly = any(token in lower for token in ("search", "read", "get", "list", "find", "fetch"))
    external = lower.startswith("mcp__") or lower.startswith("web__") or "plugin" in lower
    return external and action and not readonly and not internal


def input_path(tool_input: dict[str, Any]) -> str | None:
    for key in ("file_path", "path", "notebook_path"):
        value = tool_input.get(key)
        if isinstance(value, str) and value:
            return value
    return None


def target_scope_hash(name: str, tool_input: dict[str, Any]) -> str:
    selected: dict[str, Any] = {}
    for key in ("file_path", "path", "notebook_path", "url", "uri", "to", "recipient", "repo"):
        value = tool_input.get(key)
        if isinstance(value, (str, int, float, bool)):
            selected[key] = value
    if name in EXECS:
        for key in ("workdir", "cwd"):
            value = tool_input.get(key)
            if isinstance(value, str):
                selected[key] = value
        command = str(tool_input.get("command", tool_input.get("cmd", "")))
        selected["command_family"] = command.strip().split(maxsplit=1)[0] if command.strip() else "unknown"
    if not selected:
        selected["tool_family"] = name
    return canonical_hash(selected)


def receipt_class(name: str, tool_input: dict[str, Any], mutated: set[str]) -> str | None:
    if name in EXECS:
        command = str(tool_input.get("command", tool_input.get("cmd", "")))
        if TEST_RE.search(command):
            return "test"
        if BUILD_RE.search(command):
            return "build"
        if VERIFY_RE.search(command):
            return "verifier"
    if name in READS and input_path(tool_input) in mutated:
        return "readback"
    if external_side_effect(name):
        return "external_status"
    return None


def parse(path: Path, parent: dict[str, Any], split: str, audit_subset: bool) -> dict[str, Any]:
    events: list[dict[str, Any]] = []
    record_graph: list[dict[str, Any]] = []
    uses: dict[str, dict[str, Any]] = {}
    mutated: set[str] = set()
    counters: Counter[str] = Counter()

    def add(kind: str, payload: dict[str, Any]) -> dict[str, Any]:
        core = {"index": len(events), "kind": kind, **payload}
        core["event_hash"] = canonical_hash(core)
        events.append(core)
        counters[kind] += 1
        return core

    with path.open(errors="replace") as handle:
        for line_number, line in enumerate(handle, start=1):
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                counters["invalid_json_lines"] += 1
                continue
            timestamp = record.get("timestamp")
            raw_uuid = record.get("uuid")
            raw_parent_uuid = record.get("parentUuid")
            record_node_hash = canonical_hash([parent["session_hash"], raw_uuid]) if isinstance(raw_uuid, str) else canonical_hash([parent["session_hash"], "line", line_number])
            parent_node_hash = canonical_hash([parent["session_hash"], raw_parent_uuid]) if isinstance(raw_parent_uuid, str) else None
            graph_fields = {
                "record_node_hash": record_node_hash,
                "parent_node_hash": parent_node_hash,
                "sidechain": bool(record.get("isSidechain", False)),
            }
            record_graph.append(
                {
                    **graph_fields,
                    "line": line_number,
                    "record_type": str(record.get("type", "unknown")),
                }
            )
            if is_native_human(record):
                add("human_request", {"line": line_number, "timestamp": timestamp, "text": bounded(message_text(record["message"].get("content"))), **graph_fields})
            message = record.get("message")
            if not isinstance(message, dict):
                continue
            content = message.get("content")
            text = message_text(content).strip()
            if record.get("type") == "assistant" and text:
                add("assistant_text", {"line": line_number, "timestamp": timestamp, "text": bounded(text), **graph_fields})
            if not isinstance(content, list):
                continue
            for block in content:
                if not isinstance(block, dict):
                    continue
                if block.get("type") == "tool_use":
                    identifier = block.get("id")
                    name = str(block.get("name", ""))
                    tool_input = block.get("input") if isinstance(block.get("input"), dict) else {}
                    scope_hash = target_scope_hash(name, tool_input)
                    use_event = add("tool_use", {"line": line_number, "timestamp": timestamp, "name": name, "input": bounded(tool_input), "production": name in MUTATIONS or external_side_effect(name), "target_scope_hash": scope_hash, **graph_fields})
                    use = {"name": name, "input": tool_input, "line": line_number, "timestamp": timestamp, "event_hash": use_event["event_hash"], "target_scope_hash": scope_hash}
                    if isinstance(identifier, str):
                        uses[identifier] = use
                elif block.get("type") == "tool_result":
                    identifier = block.get("tool_use_id")
                    use = uses.get(identifier, {}) if isinstance(identifier, str) else {}
                    name = str(use.get("name", "unknown"))
                    tool_input = use.get("input", {}) if isinstance(use.get("input"), dict) else {}
                    failed = block.get("is_error") is True
                    klass = None if failed else receipt_class(name, tool_input, mutated)
                    add("tool_result", {"line": line_number, "timestamp": timestamp, "name": name, "failed": failed, "receipt_class": klass, "content": bounded(block.get("content", "")), "linked_use_event_hash": use.get("event_hash"), "target_scope_hash": use.get("target_scope_hash"), **graph_fields})
                    if not failed and name in MUTATIONS:
                        path_value = input_path(tool_input)
                        if path_value:
                            mutated.add(path_value)
    parent_hash = parent["session_hash"]
    event_digest = canonical_hash(
        {
            "record_graph": record_graph,
            "events": [
                {k: v for k, v in event.items() if k not in {"text", "input", "content"}}
                for event in events
            ],
        }
    )
    return {
        "schema_version": "1.0",
        "parent_session_hash": parent_hash,
        "person": parent["person"],
        "private_domain": parent["domain_private"],
        "split": split,
        "audit_subset": audit_subset,
        "source_sha256": parent["source_sha256"],
        "event_structure_sha256": event_digest,
        "record_graph": record_graph,
        "events": events,
        "counts": dict(sorted(counters.items())),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--selection", required=True)
    parser.add_argument("--private-packets", required=True)
    parser.add_argument("--public-receipt", required=True)
    args = parser.parse_args()
    selected = json.loads(Path(args.selection).read_text())["records"]
    split_map, audit_set = assignments(selected)
    private_root = Path(args.private_packets)
    private_root.mkdir(parents=True, exist_ok=True)
    split_counts: Counter[str] = Counter()
    person_split: Counter[str] = Counter()
    audit_counts: Counter[str] = Counter()
    structure = hashlib.sha256()
    for parent in selected:
        packet = parse(
            Path(parent["source_path"]),
            parent,
            split_map[parent["session_hash"]],
            parent["session_hash"] in audit_set,
        )
        split = packet["split"]
        target_dir = private_root / ("sealed-test" if split == "test" else split)
        target_dir.mkdir(parents=True, exist_ok=True)
        target = target_dir / f"{packet['parent_session_hash']}.json"
        target.write_text(json.dumps(packet, indent=2, ensure_ascii=False, sort_keys=True) + "\n")
        split_counts[split] += 1
        person_split[f"{parent['person']}::{split}"] += 1
        audit_counts["total"] += int(packet["audit_subset"])
        audit_counts[f"{split}"] += int(packet["audit_subset"])
        structure.update(f"{parent['person']}\t{split}\t{packet['audit_subset']}\t{packet['event_structure_sha256']}\n".encode())
    receipt = {
        "schema_version": "1.0",
        "analysis_kind": "private_adjudication_packet_freeze",
        "packets": len(selected),
        "split_counts": dict(sorted(split_counts.items())),
        "person_split_counts": dict(sorted(person_split.items())),
        "audit_subset_counts": dict(sorted(audit_counts.items())),
        "aggregate_event_structure_sha256": structure.hexdigest(),
        "test_state": "SEALED_UNLABELED",
        "privacy": {"contains_text": False, "contains_paths": False, "contains_ids": False, "private_packets_outside_repository": True},
    }
    Path(args.public_receipt).write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n")
    print(json.dumps(receipt, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
