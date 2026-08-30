# Evidence-Bound Workflow Certification — Method Artifact

This repository accompanies the manuscript **“Evidence-Bound Operational
Certification for Agentic Workflows: Dependency-Aware Estimation, Recovery, and
Refusal.”** It contains the disclosure-safe method surface: schemas, protocols,
deterministic reconstruction and scoring code, tests, synthetic contract
fixtures, aggregate result receipts, and cryptographic bindings to private
authorities.

This is **not an open transcript dataset**. Raw workflow text, commands, paths,
repository content, identifiers, private domain labels, quotations, and
person-level outcomes are intentionally excluded. Consequently, the private
empirical rows cannot be reconstructed from this repository. The artifact is
intended to make the method, refusal semantics, aggregate claims, and synthetic
contract tests inspectable without publishing confidential work records.

## Quick start

Requirements: Python 3.10 or newer and standard Unix shell tools.

```sh
./reproduce.sh
```

The command verifies the release manifest and runs the dependency-free unit test
suite. The tests cover fail-closed outcome validation, request-rooted structural
reconstruction, evidence admission, primary-episode selection, model utilities,
guard contracts, and Claude/Codex adapter edge cases.

## Layout

- `method/` — executable protocols, schemas, tests, synthetic fixtures, and
  privacy-preserving freeze/score receipts.
- `results/original-heldout/` — aggregate frozen held-out score receipt.
- `results/local-external/` — aggregate no-refit Claude/Codex score receipt.
- `results/guard-ceiling/` — aggregate synthetic contract-intervention receipt.
- `SHA256SUMS` — release manifest.

## Claim boundary

The reported estimator addresses post-run **operational certification**: whether
a request-rooted workflow reached an evidenced terminal operational state. It
does not establish semantic task correctness, person/model/vendor reliability,
causal recovery effects, production guard effectiveness, safety certification,
or organizational prevalence. The contemporary cohort contains 43 operational
successes and one failure, so it supports transfer of score direction across two
additional log schemas but not failure discrimination.

## Data governance

The underlying records were pre-existing logs from four collaborating team
members. No participants were recruited and no research intervention was
introduced. The data-controlling organization and participating team authorized
the bounded internal reuse. No institutional review board reviewed the work,
and the authors do not claim approval or exemption.

## License status

No license is granted by default. A code/data license will be added only after
the authors complete their release-rights review. The repository is public for
inspection and journal review, not an implied waiver of rights.
