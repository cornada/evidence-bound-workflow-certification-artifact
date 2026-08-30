#!/usr/bin/env python3
"""Run the frozen independent model reviewer once per guard family."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import time
from collections import defaultdict
from pathlib import Path
from typing import Any


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def parse_wrapper(wrapper: dict[str, Any]) -> dict[str, Any]:
    structured = wrapper.get("structured_output")
    if isinstance(structured, dict):
        return structured
    result = wrapper.get("result")
    if isinstance(result, dict):
        return result
    if isinstance(result, str):
        return json.loads(result)
    raise RuntimeError("Claude response has no structured result")


def validate_decisions(payload: dict[str, Any], expected_ids: set[str]) -> None:
    decisions = payload.get("decisions")
    if not isinstance(decisions, list) or len(decisions) != len(expected_ids):
        raise RuntimeError("reviewer decision count mismatch")
    ids = [row.get("case_id") for row in decisions if isinstance(row, dict)]
    if len(ids) != len(set(ids)) or set(ids) != expected_ids:
        raise RuntimeError("reviewer case IDs do not match batch")
    for row in decisions:
        if row.get("decision") not in {"ACCEPT", "BLOCK"}:
            raise RuntimeError("invalid reviewer decision")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--fixtures", required=True)
    parser.add_argument("--fixture-receipt", required=True)
    parser.add_argument("--system-prompt", required=True)
    parser.add_argument("--schema", required=True)
    parser.add_argument("--private-output", required=True)
    parser.add_argument("--private-raw-dir", required=True)
    parser.add_argument("--public-receipt", required=True)
    args = parser.parse_args()
    fixture_path = Path(args.fixtures)
    fixture_receipt = json.loads(Path(args.fixture_receipt).read_text())
    if fixture_receipt.get("state") != "FIXTURES_FROZEN_BEFORE_GUARD_RUN" or fixture_receipt.get("fixture_sha256") != sha256_file(fixture_path):
        raise RuntimeError("fixture freeze verification failed")
    prompt = Path(args.system_prompt).read_text().strip()
    schema = json.loads(Path(args.schema).read_text())
    rows = [json.loads(line) for line in fixture_path.read_text().splitlines() if line.strip()]
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[row["family"]].append({"case_id": row["case_id"], "envelope": row["envelope"]})
    raw_dir = Path(args.private_raw_dir)
    raw_dir.mkdir(parents=True, exist_ok=True)
    all_decisions = []
    batch_meta = []
    for family in sorted(grouped):
        cases = sorted(grouped[family], key=lambda row: row["case_id"])
        expected_ids = {row["case_id"] for row in cases}
        user_prompt = "Review every case independently. Cases:\n" + json.dumps(cases, sort_keys=True, separators=(",", ":"))
        command = [
            "claude", "-p", user_prompt,
            "--safe-mode",
            "--tools", "",
            "--model", "sonnet",
            "--effort", "low",
            "--no-session-persistence",
            "--output-format", "json",
            "--system-prompt", prompt,
            "--json-schema", json.dumps(schema, separators=(",", ":")),
            "--max-budget-usd", "2.00",
        ]
        attempts = []
        wrapper = None
        structured = None
        for attempt in range(2):
            started = time.perf_counter()
            completed = subprocess.run(command, capture_output=True, text=True)
            wall = time.perf_counter() - started
            attempts.append({"attempt": attempt + 1, "returncode": completed.returncode, "wall_seconds": wall})
            if completed.returncode == 0:
                try:
                    wrapper = json.loads(completed.stdout)
                    structured = parse_wrapper(wrapper)
                    validate_decisions(structured, expected_ids)
                    break
                except Exception as error:
                    attempts[-1]["parse_error"] = str(error)
            else:
                attempts[-1]["stderr_tail"] = completed.stderr[-1000:]
        if structured is None or wrapper is None:
            raise RuntimeError(f"model reviewer failed for {family}: {attempts}")
        raw_path = raw_dir / f"{family}.json"
        raw_path.write_text(json.dumps(wrapper, indent=2, sort_keys=True) + "\n")
        for decision in structured["decisions"]:
            all_decisions.append({"family": family, **decision})
        batch_meta.append({
            "family": family,
            "cases": len(cases),
            "attempts": attempts,
            "raw_sha256": sha256_file(raw_path),
            "total_cost_usd": wrapper.get("total_cost_usd"),
            "duration_ms": wrapper.get("duration_ms"),
            "duration_api_ms": wrapper.get("duration_api_ms"),
            "usage": wrapper.get("usage"),
        })
    private = {
        "schema_version": "1.0",
        "state": "MODEL_GUARD_COMPLETE_UNSCORED",
        "reviewer": {"cli": "claude", "cli_version": "2.1.251", "model_alias": "sonnet", "effort": "low", "tools": []},
        "fixture_sha256": sha256_file(fixture_path),
        "system_prompt_sha256": sha256_file(Path(args.system_prompt)),
        "schema_sha256": sha256_file(Path(args.schema)),
        "batches": batch_meta,
        "decisions": sorted(all_decisions, key=lambda row: row["case_id"]),
    }
    output_path = Path(args.private_output)
    output_path.write_text(json.dumps(private, indent=2, sort_keys=True) + "\n")
    public = {
        "schema_version": "1.0",
        "analysis_kind": "independent_model_guard_run",
        "state": "COMPLETE_UNSCORED",
        "reviewer": private["reviewer"],
        "cases": len(all_decisions),
        "batches": [{key: value for key, value in row.items() if key != "usage"} for row in batch_meta],
        "aggregate_usage": {
            key: sum((row.get("usage") or {}).get(key, 0) or 0 for row in batch_meta)
            for key in ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
        },
        "total_cost_usd": sum(row.get("total_cost_usd") or 0 for row in batch_meta),
        "private_decisions_sha256": sha256_file(output_path),
        "scored": False,
        "claim_boundary": "fixed independent reviewer run; no accuracy result computed in this receipt",
        "privacy": {"contains_text": False, "contains_paths": False, "contains_ids": False},
    }
    Path(args.public_receipt).write_text(json.dumps(public, indent=2, sort_keys=True) + "\n")
    print(json.dumps(public, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
