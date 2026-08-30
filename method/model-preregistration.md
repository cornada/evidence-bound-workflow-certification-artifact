# INC-12 Frozen Model Protocol

**Frozen on:** 2026-08-29  
**State at freeze:** development and validation labels finalized; held-out test packets remain `SEALED_UNLABELED`  
**Estimand:** post-run certification of whether an observed request-rooted workflow reached operational mission success. This is not pre-run forecasting and not a person, model, or organization effect.

## Unit and outcomes

The sampling unit is one outcome-blind primary episode per frozen parent session. Parent sessions never cross splits.

Primary binary outcome:

- `1`: `Y_op` is `PASS_FIRST` or `RECOVERED_PASS`;
- `0`: `Y_op` is `FATAL_FAIL`;
- not scored: `Y_op` is `UNCERTIFIED`.

Required sensitivity outcomes:

1. strict task completion: `Y_task=PASS` versus `Y_task in {PARTIAL, FAIL}`, excluding `UNCERTIFIED`;
2. first-pass operation: `Y_op=PASS_FIRST` versus `Y_op in {RECOVERED_PASS, FATAL_FAIL}`, excluding `UNCERTIFIED`;
3. complete-case task completion: `Y_task=PASS` versus `Y_task=FAIL`, excluding `PARTIAL` and `UNCERTIFIED`.

No missing or uncertified outcome is recoded as failure. Coverage is reported separately for every estimator and outcome definition.

## Structural feature boundary

Features are reconstructed deterministically from pre-existing packet annotations and graph topology. Extraction may read only event kind, event index, record-parent links, sidechain flag, production flag, failed flag, receipt class, and opaque target-scope equality. It must not read request text, assistant text, tool input, tool-result content, person name, private domain, model/vendor identity, raw path, or semantic outcome.

One primary test episode is chosen per parent with the already frozen outcome-blind rule: prefer any receipt-bearing candidate; maximize receipt rank `test > build > verifier > readback > external_status`; then latest event; then opaque episode hash. The extractor must reproduce all 120 frozen development/validation episode hashes before it is allowed to emit held-out features.

Frozen numeric features are:

- `log1p_tool_calls`;
- `log1p_production_calls`;
- `log1p_receipts`;
- `log1p_failures`;
- `has_failure`;
- `has_linked_recovery`;
- `log1p_unresolved_failures`;
- `recovery_fraction = linked unique failures / failures`, zero when there is no failure;
- `strongest_receipt_rank / 5`;
- `scoped_evidence_fraction` among receipts and failures;
- `log1p_distinct_target_scopes`;
- `branching_present` within the request-rooted record graph;
- `sidechain_present`;
- `log1p_graph_depth` from request root.

No operator or private-domain fixed effect is permitted in a headline model. Person- and domain-stratified scores are descriptive sensitivity checks only and remain private unless disclosure-safe aggregation is possible.

## Admission and abstention

`M0` and `M1` always emit a probability for a structurally valid episode with at least one tool call. `M2` emits `UNCERTIFIED` instead of a probability when any of the following holds:

- no receipt and no explicit failure result is present;
- neither a receipt nor a failure has an opaque target-scope binding;
- graph reconstruction cannot bind the selected episode to exactly one frozen parent and request root;
- a required numeric feature is invalid or non-finite.

This rule is frozen before held-out feature extraction. Abstentions are never imputed for Brier, log-loss, or ECE; all reports include both conditional score and coverage.

## Estimators

### M0 — assigned independent

TR-002 assigns component reliability `p0=0.95` and composes a serial workflow as:

`P(success) = p0 ^ n_tool_calls`.

No parameter is learned.

### M1 — empirical independent

Estimate a single component success probability from development traces only:

`p1 = (successful_tool_results + 0.5) / (all_tool_results + 1)`.

This is Jeffreys smoothing. A result is structurally successful when it is not marked failed; no result content is inspected. Compose the episode under independence as:

`P(success) = p1 ^ n_tool_calls`.

This estimator intentionally has no recovery or dependency term.

### M2 — evidence-bound graph

Fit an L2-regularized logistic regression to certified development `Y_op` using the frozen structural features above. Preprocessing is fitted on development only: continuous features are centered and scaled; binary features are left as 0/1. Candidate inverse-regularization values are `C in {0.03, 0.1, 0.3, 1.0, 3.0}`. Choose the value with minimum validation Brier score among admitted, certified records; ties within `1e-12` choose the smaller `C`. Refit preprocessing and the selected model on certified development plus validation records, then freeze held-out predictions.

Use deterministic `liblinear`, intercept enabled, `class_weight=None`, and fixed random seed `20260829`. No additional feature selection, interaction search, probability calibration, or threshold tuning is allowed. `M2` differs from `M1` through observed evidence strength, graph structure, failures, and explicit recovery transitions; it is a terminal certification estimator, not an early-warning model.

## Evaluation

Primary test metrics on admitted, certified primary outcomes:

- coverage with Wilson 95% interval;
- Brier score;
- log loss with probabilities clipped to `[1e-6, 1-1e-6]`;
- expected calibration error with five equal-width bins, retaining empty bins as empty;
- paired episode-level bootstrap 95% confidence intervals for metric differences, 10,000 resamples, seed `20260829`.

Headline comparison:

`relative Brier improvement = (Brier_M1 - Brier_M2) / Brier_M1`.

M1-versus-M2 paired scoring uses the intersection of certified episodes on which M2 emits a probability. M0 is a diagnostic baseline. Report M2's selective coverage separately so abstention cannot manufacture a calibration win.

The dependence/recovery materiality check is the absolute M2-minus-M1 probability difference on held-out episodes with at least one failure or linked recovery. It passes only if the mean absolute change is at least 0.10 and its direction/size is reported with a paired bootstrap interval. This is an estimate change, not a causal recovery effect.

## Freeze and unsealing order

1. Hash this protocol and the structural extractor.
2. Verify exact reproduction of all 120 frozen development/validation primary episode hashes.
3. Extract structural features for all splits without reading text/content or outcomes.
4. Fit M1 and tune/finalize M2 using development/validation only.
5. Write immutable held-out predictions, estimator parameters, code hashes, feature-table hash, and prediction hash to private storage; write only aggregate, identifier-free hashes publicly.
6. Only then open and adjudicate the 30 held-out packets, including the eight frozen blinded-repeat records.
7. Score exactly once under this protocol. Any post-unsealing alternative is labeled exploratory.

## Decision boundary

The seed's existing GO/REFRAME/KILL thresholds remain authoritative. Because the held-out certified sample may be small, confidence intervals and raw denominators are mandatory; a point estimate alone cannot be described as robust external validation.
