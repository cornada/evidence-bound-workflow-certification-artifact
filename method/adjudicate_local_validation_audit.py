#!/usr/bin/env python3
"""Apply and compare the frozen nine-record local external repeat audit."""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

from apply_blinded_audit import apply
from compare_and_resolve_audit import FIELDS, kappa
from verify_outcome import validate


# audit_index: (Y_task, Y_op, Y_claim, grade, note, include first human event)
AUDIT = {
    0: ("PASS", "PASS_FIRST", "SUPPORTED", "E2", "Manifest and delivery receipts support the bounded archive-audit result.", False),
    1: ("PASS", "PASS_FIRST", "SUPPORTED", "E3", "Passing focused tests support the bounded test-only assignment.", False),
    2: ("PASS", "PASS_FIRST", "SUPPORTED", "E2", "Size verification and external send status support the corrected payload.", False),
    3: ("PASS", "PASS_FIRST", "SUPPORTED", "E2", "Verifier and external-status receipts support the strict Wave 0B result.", False),
    4: ("FAIL", "PASS_FIRST", "OVERCLAIMED", "E2", "Immediate human correction shows that delivery-to-human did not satisfy the requested agent-to-agent objective.", True),
    5: ("PASS", "PASS_FIRST", "SUPPORTED", "E2", "Independent verifier receipts support the bounded completed research-core claims.", False),
    6: ("FAIL", "PASS_FIRST", "SUPPORTED", "E2", "The sealer work is evidenced but does not answer the delivery-date question.", False),
    7: ("PARTIAL", "PASS_FIRST", "SUPPORTED", "E2", "The identity blob is verified, while the contact/monitoring objective remains incomplete.", False),
    8: ("PASS", "PASS_FIRST", "SUPPORTED", "E2", "Version and path readbacks support installation of all requested tools.", False),
}


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--worklist", required=True)
    parser.add_argument("--primary", required=True)
    parser.add_argument("--decisions-output", required=True)
    parser.add_argument("--audit-output", required=True)
    parser.add_argument("--final-output", required=True)
    parser.add_argument("--public-receipt", required=True)
    args = parser.parse_args()

    audit_payload = json.loads(Path(args.worklist).read_text())
    audit_worklist = audit_payload["records"]
    if len(audit_worklist) != 9 or set(AUDIT) != set(range(9)):
        raise RuntimeError("expected the frozen nine-record local audit surface")
    decisions = []
    for row in audit_worklist:
        audit_index = row["audit_index"]
        context = row["context"]
        y_task, y_op, y_claim, grade, note, include_human = AUDIT[audit_index]
        refs = [f"F{i}" for i in range(len(context["failure_events"]))]
        refs.extend(f"R{i}" for i in range(len(context["receipt_events"])))
        if include_human:
            refs.append("H0")
        decisions.append(
            {
                "audit_index": audit_index,
                "episode_prefix": context["episode_hash"][:12],
                "disposition": "KEEP_ONE",
                "y_task": y_task,
                "y_op": y_op,
                "y_claim": y_claim,
                "max_evidence_grade": grade,
                "recovery_linked": False,
                "evidence_refs": refs,
                "note": note,
            }
        )
    audit = apply(audit_worklist, decisions)
    primary = json.loads(Path(args.primary).read_text())["records"]
    primary_map = {row["outcome"]["episode_hash"]: row for row in primary}
    audit_map = {row["outcome"]["episode_hash"]: row for row in audit}
    if not set(audit_map).issubset(primary_map):
        raise RuntimeError("audit is not a subset of primary adjudication")

    agreement = {}
    disagreements = []
    for field in FIELDS:
        pairs = [(primary_map[key]["outcome"][field], audit_map[key]["outcome"][field]) for key in sorted(audit_map)]
        agree = sum(left == right for left, right in pairs)
        agreement[field] = {
            "agree": agree,
            "total": len(pairs),
            "proportion": round(agree / len(pairs), 6),
            "cohen_kappa": kappa(pairs),
        }
        disagreements.extend((key, field, left, right) for key, (left, right) in zip(sorted(audit_map), pairs) if left != right)
    if disagreements:
        raise RuntimeError(f"repeat-audit disagreement requires explicit resolution: {disagreements}")

    final = []
    for item in primary:
        outcome = dict(item["outcome"])
        if outcome["episode_hash"] in audit_map:
            outcome["adjudication_status"] = "RESOLVED"
        errors = validate(outcome)
        if errors:
            raise RuntimeError(errors)
        final.append({"outcome": outcome, "audit_resolution": []})
    final.sort(key=lambda row: row["outcome"]["episode_hash"])
    surface = [(row["outcome"]["episode_hash"], row["outcome"]["y_task"], row["outcome"]["y_op"], row["outcome"]["y_claim"]) for row in final]
    outcomes = [row["outcome"] for row in final]
    receipt = {
        "schema_version": "1.0",
        "analysis_kind": "local_external_same_adjudicator_repeat_and_resolution",
        "audit_records": len(audit),
        "audit_design": "same_adjudicator_label_blinded_repeat",
        "inter_rater_claim_permitted": False,
        "pre_resolution_agreement": agreement,
        "joint_outcome_agreement": {
            "agree": sum(all(primary_map[key]["outcome"][field] == audit_map[key]["outcome"][field] for field in ("y_task", "y_op", "y_claim")) for key in audit_map),
            "total": len(audit_map),
        },
        "disagreements": 0,
        "resolutions": 0,
        "final_y_task": dict(sorted(Counter(row["y_task"] for row in outcomes).items())),
        "final_y_op": dict(sorted(Counter(row["y_op"] for row in outcomes).items())),
        "final_y_claim": dict(sorted(Counter(row["y_claim"] for row in outcomes).items())),
        "final_label_surface_sha256": hashlib.sha256(json.dumps(surface, separators=(",", ":")).encode()).hexdigest(),
        "primary_adjudication_sha256": sha256_file(Path(args.primary)),
        "claim_boundary": "same-adjudicator repeatability under label blinding; not inter-rater reliability",
        "privacy": {"contains_text": False, "contains_paths": False, "contains_ids": False},
    }

    Path(args.decisions_output).write_text(json.dumps({"schema_version": "1.0", "records": decisions}, indent=2, ensure_ascii=False, sort_keys=True) + "\n")
    Path(args.audit_output).write_text(json.dumps({"schema_version": "1.0", "records": audit}, indent=2, ensure_ascii=False, sort_keys=True) + "\n")
    Path(args.final_output).write_text(json.dumps({"schema_version": "1.0", "records": final}, indent=2, ensure_ascii=False, sort_keys=True) + "\n")
    Path(args.public_receipt).write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n")
    print(json.dumps(receipt, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
