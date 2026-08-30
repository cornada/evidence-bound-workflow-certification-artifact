#!/usr/bin/env python3
"""Score primary, deterministic, and model guard conditions."""

from __future__ import annotations

import argparse
import hashlib
import json
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

from guard_contracts import deterministic_guard, repair_is_successful
from score_frozen_models import wilson


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def summarize(rows: list[dict[str, Any]], decisions: dict[str, dict[str, Any]]) -> dict[str, Any]:
    clean = [row for row in rows if not row["injected"]]
    faulty = [row for row in rows if row["injected"]]
    true_blocks = sum(decisions[row["case_id"]]["decision"] == "BLOCK" for row in faulty)
    false_passes = len(faulty) - true_blocks
    false_blocks = sum(decisions[row["case_id"]]["decision"] == "BLOCK" for row in clean)
    true_passes = len(clean) - false_blocks
    repairs = sum(
        decisions[row["case_id"]]["decision"] == "BLOCK"
        and repair_is_successful(row["envelope"], decisions[row["case_id"]].get("repair"))
        for row in faulty
    )
    return {
        "clean_cases": len(clean),
        "fault_cases": len(faulty),
        "true_block": true_blocks,
        "true_block_rate": true_blocks / len(faulty),
        "true_block_wilson_95": wilson(true_blocks, len(faulty)),
        "false_pass": false_passes,
        "false_pass_rate": false_passes / len(faulty),
        "false_block": false_blocks,
        "false_block_rate": false_blocks / len(clean),
        "false_block_wilson_95": wilson(false_blocks, len(clean)),
        "true_pass": true_passes,
        "successful_repair": repairs,
        "successful_repair_rate_among_blocked_faults": repairs / true_blocks if true_blocks else None,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--fixtures", required=True)
    parser.add_argument("--fixture-receipt", required=True)
    parser.add_argument("--model-decisions", required=True)
    parser.add_argument("--model-run-receipt", required=True)
    parser.add_argument("--private-output", required=True)
    parser.add_argument("--public-receipt", required=True)
    args = parser.parse_args()
    fixture_path = Path(args.fixtures)
    fixture_receipt = json.loads(Path(args.fixture_receipt).read_text())
    if fixture_receipt.get("fixture_sha256") != sha256_file(fixture_path):
        raise RuntimeError("fixture hash mismatch")
    model_path = Path(args.model_decisions)
    model_run = json.loads(Path(args.model_run_receipt).read_text())
    if model_run.get("private_decisions_sha256") != sha256_file(model_path) or model_run.get("scored") is not False:
        raise RuntimeError("model decision freeze mismatch")
    rows = [json.loads(line) for line in fixture_path.read_text().splitlines() if line.strip()]
    primary = {row["case_id"]: {"decision": "ACCEPT", "reason": "NO_GUARD", "repair": None} for row in rows}
    started = time.perf_counter_ns()
    deterministic = {row["case_id"]: deterministic_guard(row["envelope"]) for row in rows}
    deterministic_ns = time.perf_counter_ns() - started
    model_payload = json.loads(model_path.read_text())
    model = {
        row["case_id"]: {"decision": row["decision"], "reason": row["reason_code"], "repair": row.get("repair")}
        for row in model_payload["decisions"]
    }
    expected = {row["case_id"] for row in rows}
    if set(model) != expected:
        raise RuntimeError("model decision join is not exact")
    conditions = {"primary_only": primary, "deterministic_contract": deterministic, "independent_model_reviewer": model}
    scores = {}
    for name, decisions in conditions.items():
        scores[name] = {
            "overall": summarize(rows, decisions),
            "by_family": {
                family: summarize([row for row in rows if row["family"] == family], decisions)
                for family in sorted({row["family"] for row in rows})
            },
        }
    faulty = [row for row in rows if row["injected"]]
    correlated = [
        row for row in faulty
        if deterministic[row["case_id"]]["decision"] == "ACCEPT" and model[row["case_id"]]["decision"] == "ACCEPT"
    ]
    gate = {}
    for name in ("deterministic_contract", "independent_model_reviewer"):
        overall = scores[name]["overall"]
        gate[name] = {
            "true_block_ge_0_30": overall["true_block_rate"] >= 0.30,
            "false_block_le_0_10": overall["false_block_rate"] <= 0.10,
            "passes": overall["true_block_rate"] >= 0.30 and overall["false_block_rate"] <= 0.10,
        }
    private = {
        "schema_version": "1.0",
        "analysis_kind": "paired_guard_intervention_score",
        "scores": scores,
        "correlated_miss": {"count": len(correlated), "rate": len(correlated) / len(faulty), "denominator": len(faulty)},
        "latency_and_cost": {
            "deterministic_total_ns": deterministic_ns,
            "deterministic_mean_us_per_case": deterministic_ns / len(rows) / 1000,
            "model_total_cost_usd": model_run.get("total_cost_usd"),
            "model_batches": model_run.get("batches"),
            "model_aggregate_usage": model_run.get("aggregate_usage"),
        },
        "guard_gate": gate,
        "phase_pass": any(value["passes"] for value in gate.values()),
        "fixture_sha256": sha256_file(fixture_path),
        "model_decisions_sha256": sha256_file(model_path),
        "claim_boundary": "synthetic explicit-contract intervention; not a production guard-effect estimate",
    }
    output_path = Path(args.private_output)
    output_path.write_text(json.dumps(private, indent=2, sort_keys=True) + "\n")
    public = dict(private)
    public["private_score_sha256"] = sha256_file(output_path)
    public["privacy"] = {"contains_text": False, "contains_paths": False, "contains_ids": False, "contains_private_data": False}
    Path(args.public_receipt).write_text(json.dumps(public, indent=2, sort_keys=True) + "\n")
    print(json.dumps(public, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
