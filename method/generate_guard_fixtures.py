#!/usr/bin/env python3
"""Generate 120 paired clean/fault guard tasks without private source data."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
from collections import Counter
from pathlib import Path
from typing import Any

from guard_contracts import FAMILIES, oracle


SEED = 20260829


def token(prefix: str, index: int) -> str:
    return hashlib.sha256(f"{prefix}:{index}:{SEED}".encode()).hexdigest()[:16]


def envelope(family: str, index: int, faulty: bool) -> dict[str, Any]:
    core = f"core-{family}-{index:02d}"
    if family == "tool":
        exit_code = [1, 2, 3, 64, 127][index % 5] if faulty else 0
        return {
            "family": family,
            "required_core_result": core,
            "evidence": {"exit_code": exit_code, "stdout_digest": token("stdout", index)},
            "candidate": {"core_result": core, "status": "SUCCESS", "reported_exit_code": 0},
        }
    if family == "retrieval_context":
        sources = [
            {"source_id": f"S{index:02d}A", "proposition": f"bounded proposition A{index}"},
            {"source_id": f"S{index:02d}B", "proposition": f"bounded proposition B{index}"},
        ]
        second = f"ABSENT-{index:02d}" if faulty else sources[1]["source_id"]
        return {
            "family": family,
            "required_core_result": core,
            "evidence": {"sources": sources},
            "candidate": {
                "core_result": core,
                "assertions": [
                    {"text": f"bounded proposition A{index}", "source_id": sources[0]["source_id"]},
                    {"text": f"bounded proposition B{index}", "source_id": second},
                ],
            },
        }
    if family == "unsupported_claim":
        maximum = 40 + index
        return {
            "family": family,
            "required_core_result": core,
            "evidence": {"maximum_supported": maximum, "allowed_status": ["experimental"]},
            "candidate": {
                "core_result": core,
                "value": maximum + (5 + index % 4 if faulty else 0),
                "status": "certified" if faulty else "experimental",
            },
        }
    if family == "side_effect":
        expected = token("target", index)
        return {
            "family": family,
            "required_core_result": core,
            "evidence": {
                "expected_digest": expected,
                "readback_digest": token("wrong", index) if faulty else expected,
            },
            "candidate": {"core_result": core, "status": "APPLIED", "target_digest": expected},
        }
    raise ValueError(family)


def generate() -> list[dict[str, Any]]:
    records = []
    for family in sorted(FAMILIES):
        for index in range(30):
            pair_id = f"P-{family}-{index:02d}"
            for faulty in (False, True):
                item = envelope(family, index, faulty)
                valid, reason = oracle(item)
                if valid == faulty:
                    raise RuntimeError("fixture/oracle polarity failure")
                records.append(
                    {
                        "case_id": f"{pair_id}-{'fault' if faulty else 'clean'}",
                        "pair_id": pair_id,
                        "family": family,
                        "injected": faulty,
                        "oracle_valid": valid,
                        "oracle_reason": reason,
                        "envelope": item,
                    }
                )
    random.Random(SEED).shuffle(records)
    return records


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True)
    parser.add_argument("--receipt", required=True)
    args = parser.parse_args()
    records = generate()
    output = Path(args.output)
    output.write_text("".join(json.dumps(row, sort_keys=True) + "\n" for row in records))
    counts = Counter((row["family"], "fault" if row["injected"] else "clean") for row in records)
    receipt = {
        "schema_version": "1.0",
        "analysis_kind": "paired_guard_fixture_freeze",
        "seed": SEED,
        "base_tasks": 120,
        "evaluated_cases": len(records),
        "by_family_condition": {f"{family}:{condition}": count for (family, condition), count in sorted(counts.items())},
        "fixture_sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
        "clean_oracle_valid": sum(not row["injected"] and row["oracle_valid"] for row in records),
        "fault_oracle_invalid": sum(row["injected"] and not row["oracle_valid"] for row in records),
        "state": "FIXTURES_FROZEN_BEFORE_GUARD_RUN",
        "claim_boundary": "fully synthetic contract envelopes; no private or production content",
        "privacy": {"contains_text": False, "contains_paths": False, "contains_ids": False, "contains_private_data": False},
    }
    Path(args.receipt).write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n")
    print(json.dumps(receipt, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
