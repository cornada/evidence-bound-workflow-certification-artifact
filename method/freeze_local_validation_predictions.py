#!/usr/bin/env python3
"""Extract external-cohort features and freeze predictions before adjudication."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from collections import Counter
from pathlib import Path

import numpy as np

from extract_structural_features import episode_rows, primary
from fit_frozen_models import BINARY_FEATURES, feature_matrix


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def logistic(intercept: float, coefficients: dict[str, float], feature_names: list[str], vector: np.ndarray) -> float:
    weights = np.asarray([coefficients[name] for name in feature_names], dtype=float)
    value = float(intercept + np.dot(vector, weights))
    return 1.0 / (1.0 + math.exp(-value))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--packet-root", required=True)
    parser.add_argument("--parameters", required=True)
    parser.add_argument("--private-features", required=True)
    parser.add_argument("--private-predictions", required=True)
    parser.add_argument("--public-receipt", required=True)
    args = parser.parse_args()

    packet_root = Path(args.packet_root)
    candidates = []
    harness_by_parent: dict[str, str] = {}
    for path in sorted(packet_root.glob("*.json")):
        packet = json.loads(path.read_text())
        if packet.get("split") != "external":
            raise RuntimeError("non-external packet in local validation root")
        candidates.extend(episode_rows(packet))
        harness_by_parent[packet["parent_session_hash"]] = packet["person"]
    rows = primary(candidates)
    packet_count = len(list(packet_root.glob("*.json")))
    if len(rows) != packet_count or packet_count != 44:
        raise RuntimeError(
            f"expected exactly one primary episode for each of 44 external packets; packets={packet_count} primary={len(rows)}"
        )
    for row in rows:
        row["harness"] = harness_by_parent[row["parent_session_hash"]]

    parameters_path = Path(args.parameters)
    parameters = json.loads(parameters_path.read_text())
    if parameters.get("state") != "FROZEN_BEFORE_TEST_OUTCOMES":
        raise RuntimeError("original model parameters are not frozen")
    feature_names = parameters["feature_names"]
    means = parameters["continuous_means"]
    scales = parameters["continuous_scales"]
    p1 = float(parameters["p1_empirical"])
    predictions = []
    for row in rows:
        m0 = 0.95 ** row["n_tool_calls"]
        m1 = p1 ** row["n_tool_calls"]
        if row["m2_admitted"]:
            matrix, _, _ = feature_matrix([row], feature_names, means, scales)
            m2 = logistic(parameters["intercept"], parameters["coefficients"], feature_names, matrix[0])
            state = "PROBABILITY"
        else:
            m2 = None
            state = "UNCERTIFIED"
        predictions.append(
            {
                "episode_hash": row["episode_hash"],
                "parent_session_hash": row["parent_session_hash"],
                "harness": row["harness"],
                "m0_probability": m0,
                "m1_probability": m1,
                "m2_probability": m2,
                "m2_state": state,
            }
        )

    feature_payload = {
        "schema_version": "1.0",
        "state": "EXTERNAL_FEATURES_FROZEN_OUTCOMES_UNOPENED",
        "feature_names": feature_names,
        "records": rows,
    }
    prediction_payload = {
        "schema_version": "1.0",
        "state": "EXTERNAL_PREDICTIONS_FROZEN_OUTCOMES_UNOPENED",
        "records": predictions,
    }
    feature_path = Path(args.private_features)
    prediction_path = Path(args.private_predictions)
    feature_path.write_text(json.dumps(feature_payload, indent=2, sort_keys=True) + "\n")
    prediction_path.write_text(json.dumps(prediction_payload, indent=2, sort_keys=True) + "\n")
    by_harness = Counter(row["harness"] for row in rows)
    admitted = Counter(row["harness"] for row in rows if row["m2_admitted"])
    receipt = {
        "schema_version": "1.0",
        "analysis_kind": "frozen_original_model_on_local_source_external_cohort",
        "state": "PREDICTIONS_FROZEN_SEMANTIC_OUTCOMES_UNOPENED",
        "records": len(rows),
        "by_harness": dict(sorted(by_harness.items())),
        "m2_admitted_by_harness": dict(sorted(admitted.items())),
        "original_parameters_sha256": sha256_file(parameters_path),
        "private_features_sha256": sha256_file(feature_path),
        "private_predictions_sha256": sha256_file(prediction_path),
        "parameters_refit": False,
        "semantic_outcomes_opened": False,
        "claim_boundary": "original frozen model applied without refit; performance remains unknown until post-freeze adjudication",
        "privacy": {"contains_text": False, "contains_paths": False, "contains_ids": False},
    }
    Path(args.public_receipt).write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n")
    print(json.dumps(receipt, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
