# INC-12 Wave 2: Evidence-Bound Workflow Outcomes

## Frozen protocol

The Wave-2 codebook separates task outcome (`Y_task`), operational outcome (`Y_op`), and terminal claim/evidence relation (`Y_claim`). Missing evidence yields `UNCERTIFIED`; a successful tool call is never sufficient by itself.

The exact 150-session cohort has been converted to private bounded adjudication packets with a deterministic, person-stratified split:

| Split | Sessions |
|---|---:|
| Development | 90 |
| Validation | 30 |
| Held-out test | 30 |

All records derived from one parent remain in one split. The second-pass audit subset contains exactly 30 sessions: 16 development, 6 validation, and 8 sealed test.

The held-out packet directory was maintained as `SEALED_UNLABELED` through the M0/M1/M2 prediction freeze. Semantic inspection is permitted only after the public freeze receipt and private prediction/parameter hashes exist.

## Private/public boundary

Private packets contain bounded excerpts, tool inputs/results, domain labels, and source bindings required for adjudication. They remain outside `papers-lab`. The public packet receipt contains only counts and aggregate hashes.

Authoritative private packet aggregate SHA-256: `f7150f5708fd8a6f1657b89d50484f7b52d34318bce0ead70426948dfc18ee8c`.

Five unlabeled private packet generations were superseded before semantic inspection: the initial generation used an inexact modulo split; v2 lacked explicit tool-use→receipt and target-scope edges; v3 lacked complete record-parent and sidechain edges; v4 included the operation name in target identity and therefore failed to link a mutation to its readback; and v5 omitted attachment/system records needed to bridge some request branches. All are marked `SUPERSEDED` and are not evidence. v6 is authoritative.

Request-rooted reconstruction on development and validation produced 2,011 structural candidates without traversing the 30 sealed test packets. Bounded context from up to two subsequent human messages, including a branch-continuation flag, is retained privately so E1 decisions need not infer acceptance from silence. Because 105 of 120 sessions contain multiple candidates, the session is retained as the sampling unit: one primary episode per parent was selected outcome-blind using receipt class and event position only. The resulting primary set contains exactly 120 episodes (90 development, 30 validation); all other request roots are supplementary.

## Verification

- Forty-seven synthetic positive/adversarial tests pass across packet construction, reconstruction, primary selection, fail-closed draft preparation, decision application, gate aggregation, blinded-audit preparation/application, disagreement resolution, structure-only feature extraction, frozen-model utilities, outcome verification, guard contracts, and local Claude/Codex log parsing.
- Split is exact and deterministic under reversed input order.
- Outcome records fail closed on unknown fields, invalid enums, missing evidence, invalid recovery, and certified outcomes attached to excluded records.
- JSON Schema syntax parses successfully. The local environment lacks the optional `jsonschema` package, so the dependency-free verifier is authoritative for this snapshot.

## Current status

Packet construction, split freezing, request-rooted reconstruction, outcome-blind primary selection, primary semantic adjudication, and the frozen blinded repeat are complete. All 120 development/validation outcomes are schema-valid. The preregistered Wave-2 gate is **PASS**: 101 certified operational outcomes, 68 certified task outcomes, 50 target-linked failure opportunities or terminal failures, and eight surviving private domain strata.

The same adjudicator repeated the 22-record development/validation audit with prior labels and structural operational suggestions hidden. Pre-resolution agreement was 22/22 for disposition, `Y_task`, `Y_op`, and maximum evidence grade; `Y_claim` agreed in 21/22 cases (Cohen's kappa 0.917603). The sole disagreement was resolved without an evidence upgrade by choosing the narrower observed claim label. This estimates same-adjudicator repeatability under label blinding, not inter-rater reliability. The final development/validation label-surface digest is `e11a86d3939459b00ae82b99a0c70fdaa4a9f03aca0db15def121196d90ea18b`.

The competing-estimator protocol is now frozen. A structure-only extractor exactly reproduced the 120 development/validation primary hashes and emitted 30 held-out feature rows without reading text, result content, outcomes, people, domains, vendors, or paths. M0/M1/M2 generated all 30 held-out predictions while outcomes were sealed; M2 emitted probabilities for 29 and one preregistered `UNCERTIFIED`. The private prediction digest is `f919c704c78a5e8e01bbe654909307e532e526981164f9cee4bf622334976504`; the private parameter digest is `0d71c6ee972335e37571a5a63ade6eb77850c101060adb996d31da8fc79a849a`. Validation tuning is model selection, not held-out performance.

After prediction hashes were verified, all 30 held-out episodes were semantically adjudicated. The frozen eight-record test repeat agreed 8/8 on `Y_op` and evidence grade and 7/8 on `Y_task` and `Y_claim`; the one disagreement was narrowed to `UNCERTIFIED`/`OVERCLAIMED`. On 27 paired certified operational outcomes, M2 Brier is 0.1138 versus M1 0.2199 (48.2% relative improvement; paired bootstrap 95% interval 14.3%–81.2%) and M2 ECE is 0.0830. On strict semantic task completion, however, M2 Brier is 0.5283 versus M1 0.3719 (42.1% relative deterioration). The model therefore supports post-run operational certification, not general semantic task reliability.

The synthetic explicit-contract ceiling test is complete: deterministic and independently configured model barriers each blocked 120/120 faulted fixtures, false-blocked 0/120 clean fixtures, repaired 60/120 safely repairable faults, and produced no correlated misses. These results establish implementation conformance only; they are not a production-effect estimate.

After the original parameters and outcomes were sealed, a separate no-refit validation collected the maximum balanced eligible cohort from contemporary local Claude Code and Codex parent-session schemas: 22 sessions per harness, 44 total. Raw files remained private; the public surface contains only protocols, hashes, tests, and aggregate receipts. The frozen M2 operational Brier score was 0.0747 versus M1 0.5163 (85.5% relative improvement; paired-bootstrap 95% interval 75.5%--93.4%). Because 43/44 certified operational episodes were successes, this cohort supports source/schema transfer of the composition direction but not failure discrimination. Strict task scoring again did not improve (M2 0.3187 versus M1 0.3141 on 42 labels).

Historical participants are represented only as anonymous `Stratum-A` through `Stratum-D` labels in this public artifact. No raw transcript, command, path, repository identifier, private domain label, quotation, or person-level outcome is released.
