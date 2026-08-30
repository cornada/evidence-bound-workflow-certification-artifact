#!/usr/bin/env python3
"""Resolve the held-out blinded repeat without changing frozen predictions."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from compare_and_resolve_audit import compare_and_resolve


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--primary", required=True)
    parser.add_argument("--audit", required=True)
    parser.add_argument("--resolutions", required=True)
    parser.add_argument("--private-output", required=True)
    parser.add_argument("--public-receipt", required=True)
    args = parser.parse_args()
    primary = json.loads(Path(args.primary).read_text())["records"]
    audit = json.loads(Path(args.audit).read_text())["records"]
    resolutions = json.loads(Path(args.resolutions).read_text())["records"]
    final, receipt = compare_and_resolve(primary, audit, resolutions)
    receipt["analysis_kind"] = "heldout_blinded_repeat_agreement_and_resolution"
    receipt["held_out_test_state"] = "ADJUDICATED_AFTER_PREDICTION_FREEZE"
    receipt["prediction_state"] = "UNCHANGED_FROZEN"
    receipt.pop("wave2_decision", None)
    receipt["claim_boundary"] = "same-adjudicator test repeatability after predictions were frozen; not inter-rater reliability and not model performance"
    Path(args.private_output).write_text(json.dumps({"schema_version": "1.0", "records": final}, indent=2, ensure_ascii=False, sort_keys=True) + "\n")
    Path(args.public_receipt).write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n")
    print(json.dumps(receipt, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
