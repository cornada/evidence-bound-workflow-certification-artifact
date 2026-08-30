# INC-12 Quantitative Seed Decision

**Decision:** GO to manuscript initialization with a narrowed empirical claim.  
**Date:** 2026-08-29

## Gate results

| Preregistered condition | Result | Decision |
|---|---:|---|
| At least 150 auditable field episodes across at least three domains | 150 episodes; eight private strata | PASS |
| M2 held-out Brier improvement over M1 at least 15% | 48.23%; paired bootstrap 95% 14.29%–81.23% | PASS on point threshold; interval crosses 15% narrowly |
| M2 held-out ECE at most 0.10 | 0.08298 | PASS |
| Dependency/recovery changes estimate by at least 10 percentage points | 28.99 pp mean absolute change on nine affected test episodes | PASS |
| A guard blocks at least 30% of injected failures | 120/120 for both explicit-contract guards | PASS |
| Guard false-block rate at most 10% | 0/120 for both explicit-contract guards | PASS |

The KILL condition is not met: held-out M2 operational Brier improvement is above 5%, the dependency/recovery estimate change is material, and guard accounting includes false blocks and correlated misses.

## Mandatory narrowing

The GO applies only to **post-run operational certification from structured evidence**. It does not apply to semantic task success. On strict task completion, M2 is materially worse than M1 (Brier 0.52830 versus 0.37185; relative deterioration 42.07%). This negative sensitivity is a headline boundary, not an appendix-only caveat.

The guard result is a ceiling test on fully synthetic, explicit contracts. Perfect separation shows that these four encoded fault classes are executable; it does not estimate production guard effectiveness, novel-fault recall, or model-reviewer independence from all source-model families.

## Permitted paper claim

An evidence-bound graph estimator can improve held-out calibration of operational mission outcomes relative to assigned and empirical independence composition while refusing structurally under-evidenced episodes. The same estimator does not transfer to semantic task completion, demonstrating that operational evidence and task correctness require separate estimands. Explicit deterministic and model-review contracts can enforce four preregistered fault semantics on paired synthetic cases, subject to the stated ceiling-test limitation.

## Prohibited claim

Do not claim general agent reliability, semantic task reliability, causal recovery benefit, production guard effectiveness, aviation-grade assurance, certification, organizational reliability, person/model/vendor effects, or independent inter-rater validation.
