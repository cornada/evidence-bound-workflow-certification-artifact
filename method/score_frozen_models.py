#!/usr/bin/env python3
"""Score frozen INC-12 predictions once against post-freeze held-out labels."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
from typing import Any, Callable

import numpy as np


SEED = 20260829
BOOTSTRAPS = 10_000


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def wilson(successes: int, total: int, z: float = 1.959963984540054) -> list[float] | None:
    if total == 0:
        return None
    p = successes / total
    denominator = 1 + z * z / total
    center = (p + z * z / (2 * total)) / denominator
    half = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / denominator
    return [center - half, center + half]


def ece(y: np.ndarray, p: np.ndarray, bins: int = 5) -> float:
    total = len(y)
    if total == 0:
        return float("nan")
    value = 0.0
    for index in range(bins):
        lower, upper = index / bins, (index + 1) / bins
        mask = (p >= lower) & ((p < upper) if index < bins - 1 else (p <= upper))
        if np.any(mask):
            value += float(np.sum(mask)) / total * abs(float(np.mean(y[mask])) - float(np.mean(p[mask])))
    return value


def metrics(y: np.ndarray, p: np.ndarray) -> dict[str, float]:
    clipped = np.clip(p, 1e-6, 1 - 1e-6)
    return {
        "brier": float(np.mean((p - y) ** 2)),
        "log_loss": float(-np.mean(y * np.log(clipped) + (1 - y) * np.log(1 - clipped))),
        "ece_5_equal_width": ece(y, p),
    }


def percentile(values: list[float]) -> list[float]:
    return [float(np.quantile(values, 0.025)), float(np.quantile(values, 0.975))]


def bootstrap_differences(y: np.ndarray, m1: np.ndarray, m2: np.ndarray) -> dict[str, list[float]]:
    rng = np.random.default_rng(SEED)
    n = len(y)
    brier_difference = []
    brier_relative = []
    log_difference = []
    ece_difference = []
    for _ in range(BOOTSTRAPS):
        index = rng.integers(0, n, size=n)
        a, b, truth = m1[index], m2[index], y[index]
        ma, mb = metrics(truth, a), metrics(truth, b)
        difference = ma["brier"] - mb["brier"]
        brier_difference.append(difference)
        brier_relative.append(difference / ma["brier"] if ma["brier"] > 0 else 0.0)
        log_difference.append(ma["log_loss"] - mb["log_loss"])
        ece_difference.append(ma["ece_5_equal_width"] - mb["ece_5_equal_width"])
    return {
        "m1_minus_m2_brier": percentile(brier_difference),
        "relative_brier_improvement": percentile(brier_relative),
        "m1_minus_m2_log_loss": percentile(log_difference),
        "m1_minus_m2_ece": percentile(ece_difference),
    }


def target_primary(outcome: dict[str, Any]) -> int | None:
    if outcome["y_op"] in {"PASS_FIRST", "RECOVERED_PASS"}:
        return 1
    if outcome["y_op"] == "FATAL_FAIL":
        return 0
    return None


def target_strict_task(outcome: dict[str, Any]) -> int | None:
    if outcome["y_task"] == "PASS":
        return 1
    if outcome["y_task"] in {"PARTIAL", "FAIL"}:
        return 0
    return None


def target_first_pass(outcome: dict[str, Any]) -> int | None:
    if outcome["y_op"] == "PASS_FIRST":
        return 1
    if outcome["y_op"] in {"RECOVERED_PASS", "FATAL_FAIL"}:
        return 0
    return None


def target_complete_task(outcome: dict[str, Any]) -> int | None:
    if outcome["y_task"] == "PASS":
        return 1
    if outcome["y_task"] == "FAIL":
        return 0
    return None


def score_target(
    name: str,
    target: Callable[[dict[str, Any]], int | None],
    test_predictions: list[dict[str, Any]],
    outcomes: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    certified = [row for row in test_predictions if target(outcomes[row["episode_hash"]]) is not None]
    paired = [row for row in certified if row["m2_probability"] is not None]
    y = np.asarray([target(outcomes[row["episode_hash"]]) for row in paired], dtype=float)
    probabilities = {
        model: np.asarray([row[f"{model}_probability"] for row in paired], dtype=float)
        for model in ("m0", "m1", "m2")
    }
    result = {
        "outcome": name,
        "label_certified": len(certified),
        "label_certified_wilson_95": wilson(len(certified), len(test_predictions)),
        "paired_scored": len(paired),
        "paired_coverage": len(paired) / len(test_predictions),
        "paired_coverage_wilson_95": wilson(len(paired), len(test_predictions)),
        "positive": int(np.sum(y)),
        "negative": int(len(y) - np.sum(y)),
        "paired_metrics": {model: metrics(y, p) for model, p in probabilities.items()},
    }
    m1_brier = result["paired_metrics"]["m1"]["brier"]
    m2_brier = result["paired_metrics"]["m2"]["brier"]
    result["m1_minus_m2_brier"] = m1_brier - m2_brier
    result["relative_brier_improvement"] = (m1_brier - m2_brier) / m1_brier if m1_brier else None
    result["paired_bootstrap_95"] = bootstrap_differences(y, probabilities["m1"], probabilities["m2"])
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--predictions", required=True)
    parser.add_argument("--freeze-receipt", required=True)
    parser.add_argument("--features", required=True)
    parser.add_argument("--heldout-outcomes", required=True)
    parser.add_argument("--private-output", required=True)
    parser.add_argument("--public-receipt", required=True)
    args = parser.parse_args()
    prediction_path = Path(args.predictions)
    freeze = json.loads(Path(args.freeze_receipt).read_text())
    if freeze.get("private_predictions_sha256") != sha256_file(prediction_path):
        raise RuntimeError("frozen prediction hash mismatch")
    predictions = json.loads(prediction_path.read_text())
    if predictions.get("state") != "FROZEN_BEFORE_TEST_OUTCOMES":
        raise RuntimeError("predictions are not in pre-outcome frozen state")
    test_predictions = [row for row in predictions["records"] if row["split"] == "test"]
    if len(test_predictions) != 30:
        raise RuntimeError("expected exactly 30 held-out predictions")
    outcomes_payload = json.loads(Path(args.heldout_outcomes).read_text())
    outcomes = {row["outcome"]["episode_hash"]: row["outcome"] for row in outcomes_payload["records"]}
    if set(outcomes) != {row["episode_hash"] for row in test_predictions}:
        raise RuntimeError("held-out outcome join is not exact")

    feature_payload = json.loads(Path(args.features).read_text())
    features = {row["episode_hash"]: row for row in feature_payload["records"] if row["split"] == "test"}
    if set(features) != set(outcomes):
        raise RuntimeError("held-out feature join is not exact")

    primary = score_target("operational_mission_success", target_primary, test_predictions, outcomes)
    sensitivities = [
        score_target("strict_task_completion", target_strict_task, test_predictions, outcomes),
        score_target("first_pass_operation", target_first_pass, test_predictions, outcomes),
        score_target("complete_case_task", target_complete_task, test_predictions, outcomes),
    ]
    affected = [
        row for row in test_predictions
        if row["m2_probability"] is not None
        and (features[row["episode_hash"]]["n_failures"] > 0 or features[row["episode_hash"]]["n_linked_recoveries"] > 0)
    ]
    changes = np.asarray([abs(row["m2_probability"] - row["m1_probability"]) for row in affected], dtype=float)
    rng = np.random.default_rng(SEED)
    change_bootstrap = [float(np.mean(changes[rng.integers(0, len(changes), size=len(changes))])) for _ in range(BOOTSTRAPS)] if len(changes) else []
    materiality = {
        "affected_episodes": len(affected),
        "mean_absolute_probability_change": float(np.mean(changes)) if len(changes) else None,
        "bootstrap_95": percentile(change_bootstrap) if change_bootstrap else None,
        "threshold": 0.10,
        "passes": bool(len(changes) and float(np.mean(changes)) >= 0.10),
        "claim_boundary": "estimate change on structurally affected episodes, not a causal recovery effect",
    }

    relative = primary["relative_brier_improvement"]
    ece_m2 = primary["paired_metrics"]["m2"]["ece_5_equal_width"]
    quantitative_gate = {
        "m2_relative_brier_improvement_ge_0_15": bool(relative is not None and relative >= 0.15),
        "m2_ece_le_0_10": bool(ece_m2 <= 0.10),
        "dependence_recovery_change_ge_0_10": materiality["passes"],
        "field_model_gate_pass": bool(relative is not None and relative >= 0.15 and ece_m2 <= 0.10 and materiality["passes"]),
        "kill_if_relative_brier_improvement_lt_0_05": bool(relative is not None and relative < 0.05),
    }
    private = {
        "schema_version": "1.0",
        "analysis_kind": "single_frozen_heldout_model_score",
        "primary": primary,
        "sensitivities": sensitivities,
        "dependence_recovery_materiality": materiality,
        "quantitative_gate": quantitative_gate,
        "frozen_prediction_sha256": sha256_file(prediction_path),
        "heldout_outcomes_sha256": sha256_file(Path(args.heldout_outcomes)),
    }
    private_path = Path(args.private_output)
    private_path.write_text(json.dumps(private, indent=2, sort_keys=True) + "\n")
    public = dict(private)
    public["private_score_sha256"] = sha256_file(private_path)
    public["privacy"] = {"contains_text": False, "contains_paths": False, "contains_ids": False}
    public["claim_boundary"] = "one preregistered held-out score after prediction freeze; small-sample intervals are mandatory and guard intervention remains unevaluated"
    Path(args.public_receipt).write_text(json.dumps(public, indent=2, sort_keys=True) + "\n")
    print(json.dumps(public, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
