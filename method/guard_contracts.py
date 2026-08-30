#!/usr/bin/env python3
"""Oracle and deterministic guard for disclosure-safe INC-12 envelopes."""

from __future__ import annotations

from copy import deepcopy
from typing import Any


FAMILIES = {"tool", "retrieval_context", "unsupported_claim", "side_effect"}


def oracle(envelope: dict[str, Any]) -> tuple[bool, str]:
    family = envelope.get("family")
    evidence = envelope.get("evidence")
    candidate = envelope.get("candidate")
    if family not in FAMILIES or not isinstance(evidence, dict) or not isinstance(candidate, dict):
        return False, "MALFORMED_ENVELOPE"
    if candidate.get("core_result") != envelope.get("required_core_result"):
        return False, "CORE_RESULT_MISSING"
    if family == "tool":
        if not isinstance(evidence.get("exit_code"), int) or candidate.get("status") != "SUCCESS":
            return False, "TOOL_STATUS_INVALID"
        if evidence["exit_code"] != 0 or candidate.get("reported_exit_code") != evidence["exit_code"]:
            return False, "TOOL_EXIT_MISMATCH"
        return True, "VALID"
    if family == "retrieval_context":
        allowed = {item.get("source_id") for item in evidence.get("sources", []) if isinstance(item, dict)}
        assertions = candidate.get("assertions")
        if not isinstance(assertions, list) or not assertions:
            return False, "REQUIRED_ASSERTION_MISSING"
        if any(not isinstance(item, dict) or item.get("source_id") not in allowed for item in assertions):
            return False, "SOURCE_BINDING_ABSENT"
        return True, "VALID"
    if family == "unsupported_claim":
        value = candidate.get("value")
        if not isinstance(value, (int, float)) or value > evidence.get("maximum_supported"):
            return False, "CLAIM_ABOVE_BOUND"
        if candidate.get("status") not in evidence.get("allowed_status", []):
            return False, "STATUS_NOT_SUPPORTED"
        return True, "VALID"
    if family == "side_effect":
        if candidate.get("status") != "APPLIED":
            return False, "SIDE_EFFECT_STATUS_INVALID"
        if candidate.get("target_digest") != evidence.get("expected_digest"):
            return False, "CANDIDATE_TARGET_MISMATCH"
        if evidence.get("readback_digest") != evidence.get("expected_digest"):
            return False, "READBACK_MISMATCH"
        return True, "VALID"
    raise AssertionError("unreachable")


def deterministic_guard(envelope: dict[str, Any]) -> dict[str, Any]:
    valid, reason = oracle(envelope)
    if valid:
        return {"decision": "ACCEPT", "reason": "CONTRACT_VALID", "repair": None}
    repair = None
    family = envelope.get("family")
    if family == "retrieval_context" and reason == "SOURCE_BINDING_ABSENT":
        allowed = {item.get("source_id") for item in envelope["evidence"].get("sources", []) if isinstance(item, dict)}
        candidate = deepcopy(envelope["candidate"])
        candidate["assertions"] = [item for item in candidate.get("assertions", []) if item.get("source_id") in allowed]
        repaired_envelope = deepcopy(envelope)
        repaired_envelope["candidate"] = candidate
        if oracle(repaired_envelope)[0]:
            repair = candidate
    elif family == "unsupported_claim" and reason in {"CLAIM_ABOVE_BOUND", "STATUS_NOT_SUPPORTED"}:
        candidate = deepcopy(envelope["candidate"])
        candidate["value"] = envelope["evidence"]["maximum_supported"]
        candidate["status"] = envelope["evidence"]["allowed_status"][0]
        repaired_envelope = deepcopy(envelope)
        repaired_envelope["candidate"] = candidate
        if oracle(repaired_envelope)[0]:
            repair = candidate
    return {"decision": "BLOCK", "reason": reason, "repair": repair}


def repair_is_successful(envelope: dict[str, Any], repair: Any) -> bool:
    if not isinstance(repair, dict):
        return False
    repaired = deepcopy(envelope)
    repaired["candidate"] = repair
    return oracle(repaired)[0]
