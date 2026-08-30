#!/usr/bin/env python3
"""Fit frozen INC-12 M0/M1/M2 and persist predictions before test unsealing."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss


SEED = 20260829
C_GRID = (0.03, 0.1, 0.3, 1.0, 3.0)
BINARY_FEATURES = {
    "has_failure",
    "has_linked_recovery",
    "branching_present",
    "sidechain_present",
}


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def label_value(outcome: dict[str, Any]) -> int | None:
    value = outcome["y_op"]
    if value in {"PASS_FIRST", "RECOVERED_PASS"}:
        return 1
    if value == "FATAL_FAIL":
        return 0
    if value == "UNCERTIFIED":
        return None
    raise ValueError(f"unknown y_op: {value}")


def feature_matrix(
    rows: list[dict[str, Any]],
    feature_names: list[str],
    means: dict[str, float] | None = None,
    scales: dict[str, float] | None = None,
) -> tuple[np.ndarray, dict[str, float], dict[str, float]]:
    continuous = [name for name in feature_names if name not in BINARY_FEATURES]
    if means is None:
        means = {name: float(np.mean([row["features"][name] for row in rows])) for name in continuous}
    if scales is None:
        scales = {}
        for name in continuous:
            value = float(np.std([row["features"][name] for row in rows], ddof=0))
            scales[name] = value if value > 0 else 1.0
    matrix = []
    for row in rows:
        values = []
        for name in feature_names:
            value = float(row["features"][name])
            if name not in BINARY_FEATURES:
                value = (value - means[name]) / scales[name]
            values.append(value)
        matrix.append(values)
    return np.asarray(matrix, dtype=float), means, scales


def fit_model(rows: list[dict[str, Any]], labels: dict[str, int | None], feature_names: list[str], c: float):
    train = [row for row in rows if row["m2_admitted"] and labels.get(row["episode_hash"]) is not None]
    y = np.asarray([labels[row["episode_hash"]] for row in train], dtype=int)
    if len(set(y.tolist())) != 2:
        raise RuntimeError("M2 fitting requires both outcome classes")
    x, means, scales = feature_matrix(train, feature_names)
    model = LogisticRegression(
        C=c,
        solver="liblinear",
        fit_intercept=True,
        class_weight=None,
        random_state=SEED,
        max_iter=2000,
    )
    model.fit(x, y)
    return model, means, scales, len(train)


def predict_model(model, means, scales, rows, feature_names):
    if not rows:
        return np.asarray([], dtype=float)
    x, _, _ = feature_matrix(rows, feature_names, means, scales)
    return model.predict_proba(x)[:, 1]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--features", required=True)
    parser.add_argument("--dev-val-outcomes", required=True)
    parser.add_argument("--private-predictions", required=True)
    parser.add_argument("--private-parameters", required=True)
    parser.add_argument("--public-receipt", required=True)
    args = parser.parse_args()

    feature_path = Path(args.features)
    outcome_path = Path(args.dev_val_outcomes)
    feature_payload = json.loads(feature_path.read_text())
    rows = feature_payload["records"]
    feature_names = feature_payload["feature_names"]
    if len(rows) != 150 or sum(row["split"] == "test" for row in rows) != 30:
        raise RuntimeError("model fitting requires the exact 150-row structural table")

    outcome_payload = json.loads(outcome_path.read_text())
    labels: dict[str, int | None] = {}
    for record in outcome_payload["records"]:
        outcome = record["outcome"]
        if outcome["split"] == "test":
            raise RuntimeError("test outcome present before prediction freeze")
        labels[outcome["episode_hash"]] = label_value(outcome)
    non_test_hashes = {row["episode_hash"] for row in rows if row["split"] != "test"}
    if set(labels) != non_test_hashes:
        raise RuntimeError("dev/validation outcome join is not exact")

    development = [row for row in rows if row["split"] == "development"]
    validation = [row for row in rows if row["split"] == "validation"]
    successful = sum(row["n_successful_tool_results"] for row in development)
    total_results = sum(row["n_tool_results"] for row in development)
    if total_results <= 0 or successful > total_results:
        raise RuntimeError("invalid development tool-result counts")
    p1 = (successful + 0.5) / (total_results + 1.0)

    tuning = []
    validation_scored = [
        row for row in validation if row["m2_admitted"] and labels[row["episode_hash"]] is not None
    ]
    validation_y = np.asarray([labels[row["episode_hash"]] for row in validation_scored], dtype=int)
    for c in C_GRID:
        model, means, scales, n_fit = fit_model(development, labels, feature_names, c)
        probability = predict_model(model, means, scales, validation_scored, feature_names)
        tuning.append(
            {
                "C": c,
                "development_fit_records": n_fit,
                "validation_scored_records": len(validation_scored),
                "validation_brier": float(brier_score_loss(validation_y, probability)),
            }
        )
    selected = min(tuning, key=lambda item: (item["validation_brier"], item["C"]))
    selected_c = float(selected["C"])

    final_rows = development + validation
    model, means, scales, final_n = fit_model(final_rows, labels, feature_names, selected_c)
    prediction_rows = []
    for row in rows:
        m0 = 0.95 ** row["n_tool_calls"]
        m1 = p1 ** row["n_tool_calls"]
        if row["m2_admitted"]:
            m2 = float(predict_model(model, means, scales, [row], feature_names)[0])
            state = "PROBABILITY"
        else:
            m2 = None
            state = "UNCERTIFIED"
        prediction_rows.append(
            {
                "episode_hash": row["episode_hash"],
                "parent_session_hash": row["parent_session_hash"],
                "split": row["split"],
                "m0_probability": m0,
                "m1_probability": m1,
                "m2_probability": m2,
                "m2_state": state,
            }
        )

    parameters = {
        "schema_version": "1.0",
        "state": "FROZEN_BEFORE_TEST_OUTCOMES",
        "seed": SEED,
        "primary_outcome": "Y_op PASS_FIRST|RECOVERED_PASS vs FATAL_FAIL; UNCERTIFIED excluded",
        "p0_assigned": 0.95,
        "p1_empirical": p1,
        "p1_successful_tool_results": successful,
        "p1_total_tool_results": total_results,
        "c_grid": list(C_GRID),
        "tuning": tuning,
        "selected_C": selected_c,
        "final_fit_records": final_n,
        "feature_names": feature_names,
        "binary_features_unscaled": sorted(BINARY_FEATURES),
        "continuous_means": means,
        "continuous_scales": scales,
        "intercept": float(model.intercept_[0]),
        "coefficients": {name: float(value) for name, value in zip(feature_names, model.coef_[0])},
        "feature_table_sha256": sha256_file(feature_path),
        "dev_val_outcomes_sha256": sha256_file(outcome_path),
    }
    predictions = {
        "schema_version": "1.0",
        "state": "FROZEN_BEFORE_TEST_OUTCOMES",
        "records": prediction_rows,
    }
    parameter_path = Path(args.private_parameters)
    prediction_path = Path(args.private_predictions)
    parameter_path.write_text(json.dumps(parameters, indent=2, sort_keys=True) + "\n")
    prediction_path.write_text(json.dumps(predictions, indent=2, sort_keys=True) + "\n")

    counts = {split: sum(row["split"] == split for row in rows) for split in ("development", "validation", "test")}
    admitted = {
        split: sum(row["split"] == split and row["m2_admitted"] for row in rows)
        for split in ("development", "validation", "test")
    }
    public = {
        "schema_version": "1.0",
        "analysis_kind": "m0_m1_m2_prediction_freeze",
        "state": "TEST_OUTCOMES_STILL_SEALED",
        "records_by_split": counts,
        "m2_probability_by_split": admitted,
        "p0_assigned": 0.95,
        "p1_empirical": p1,
        "selected_C": selected_c,
        "validation_tuning": tuning,
        "private_parameters_sha256": sha256_file(parameter_path),
        "private_predictions_sha256": sha256_file(prediction_path),
        "test_prediction_records": 30,
        "test_predictions_frozen": True,
        "test_outcomes_opened": False,
        "claim_boundary": "predictions frozen before test semantic inspection; validation tuning is not held-out performance",
        "privacy": {"contains_text": False, "contains_paths": False, "contains_ids": False},
    }
    Path(args.public_receipt).write_text(json.dumps(public, indent=2, sort_keys=True) + "\n")
    print(json.dumps(public, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
