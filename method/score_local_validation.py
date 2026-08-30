#!/usr/bin/env python3
"""Score the frozen original estimator on local source-external outcomes."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from score_frozen_models import (
    BOOTSTRAPS,
    SEED,
    percentile,
    score_target,
    sha256_file,
    target_primary,
    target_strict_task,
)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--predictions", required=True)
    parser.add_argument("--freeze-receipt", required=True)
    parser.add_argument("--features", required=True)
    parser.add_argument("--outcomes", required=True)
    parser.add_argument("--private-output", required=True)
    parser.add_argument("--public-receipt", required=True)
    args = parser.parse_args()

    prediction_path = Path(args.predictions)
    freeze = json.loads(Path(args.freeze_receipt).read_text())
    if freeze.get("state") != "PREDICTIONS_FROZEN_SEMANTIC_OUTCOMES_UNOPENED":
        raise RuntimeError("external predictions were not frozen before semantic unseal")
    if freeze.get("private_predictions_sha256") != sha256_file(prediction_path):
        raise RuntimeError("frozen external prediction hash mismatch")
    predictions_payload = json.loads(prediction_path.read_text())
    if predictions_payload.get("state") != "EXTERNAL_PREDICTIONS_FROZEN_OUTCOMES_UNOPENED":
        raise RuntimeError("unexpected external prediction state")
    predictions = predictions_payload["records"]
    if len(predictions) != 44:
        raise RuntimeError("expected exactly 44 external predictions")

    outcomes_payload = json.loads(Path(args.outcomes).read_text())
    outcomes = {row["outcome"]["episode_hash"]: row["outcome"] for row in outcomes_payload["records"]}
    if set(outcomes) != {row["episode_hash"] for row in predictions}:
        raise RuntimeError("external outcome join is not exact")
    features_payload = json.loads(Path(args.features).read_text())
    features = {row["episode_hash"]: row for row in features_payload["records"]}
    if set(features) != set(outcomes):
        raise RuntimeError("external feature join is not exact")

    primary = score_target("operational_mission_success", target_primary, predictions, outcomes)
    strict_task = score_target("strict_task_completion", target_strict_task, predictions, outcomes)
    by_harness = {}
    for harness in sorted({row["harness"] for row in predictions}):
        rows = [row for row in predictions if row["harness"] == harness]
        if len(rows) < 10:
            by_harness[harness] = {"records": len(rows), "underpowered": True}
        else:
            by_harness[harness] = {
                "records": len(rows),
                "underpowered": False,
                "primary": score_target("operational_mission_success", target_primary, rows, outcomes),
                "strict_task": score_target("strict_task_completion", target_strict_task, rows, outcomes),
            }

    affected = [
        row
        for row in predictions
        if row["m2_probability"] is not None
        and (features[row["episode_hash"]]["n_failures"] > 0 or features[row["episode_hash"]]["n_linked_recoveries"] > 0)
    ]
    changes = np.asarray([abs(row["m2_probability"] - row["m1_probability"]) for row in affected], dtype=float)
    rng = np.random.default_rng(SEED)
    boot = [float(np.mean(changes[rng.integers(0, len(changes), size=len(changes))])) for _ in range(BOOTSTRAPS)] if len(changes) else []
    materiality = {
        "affected_episodes": len(affected),
        "mean_absolute_probability_change": float(np.mean(changes)) if len(changes) else None,
        "bootstrap_95": percentile(boot) if boot else None,
        "claim_boundary": "estimate change on structurally affected episodes, not a causal recovery effect",
    }
    relative = primary["relative_brier_improvement"]
    direction = "REPRODUCED" if relative is not None and relative > 0 else ("TIED" if relative == 0 else "REVERSED")
    result = {
        "schema_version": "1.0",
        "analysis_kind": "frozen_original_model_source_external_score",
        "records": len(predictions),
        "parameters_refit": False,
        "primary": primary,
        "strict_task_sensitivity": strict_task,
        "by_harness": by_harness,
        "dependence_recovery_materiality": materiality,
        "original_direction_transfer": direction,
        "frozen_prediction_sha256": sha256_file(prediction_path),
        "final_outcomes_sha256": sha256_file(Path(args.outcomes)),
        "claim_boundary": "source-external contemporary validation of the frozen estimator; not independent, prospective, person/model, or causal validation",
    }
    private_path = Path(args.private_output)
    private_path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    public = dict(result)
    public["private_score_sha256"] = sha256_file(private_path)
    public["privacy"] = {"contains_text": False, "contains_paths": False, "contains_ids": False}
    Path(args.public_receipt).write_text(json.dumps(public, indent=2, sort_keys=True) + "\n")
    print(json.dumps(public, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
