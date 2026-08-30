# INC-12 local Claude/Codex source-external validation preregistration

**Frozen:** 2026-08-29, after the original M0/M1/M2 parameters and original
held-out outcomes were sealed and scored, but before semantic inspection of the
new local cohort.

## Purpose

Test whether the already frozen operational-certification estimator transfers to
contemporary Claude and Codex parent-session logs that were absent from the
historical four-person export package. This is a source-external contemporary
validation, not a replacement, extension, or refit of the original held-out
test.

## Frozen source cohort

- Source window: 2026-06-18 00:00 UTC through 2026-08-30 04:55 UTC.
- Harnesses: local Claude Code projects and local Codex sessions.
- Exactly 22 parent sessions per harness, 44 total. This is the maximum balanced
  cohort surviving the corrected production-action rule.
- Child/subagent files are excluded.
- Current paper/reliability work is excluded by source `cwd` before selection.
- Individual files are restricted to 20 KB--50 MiB.
- Eligibility is structural: at least one human request, one production action,
  and one independently recognizable receipt (test, build, verifier, mutation
  readback, or external API status).
- If more than 22 sessions are eligible for a harness, selection is the first 22
  under SHA-256 order with salt `INC-12-local-validation-v1:<harness>`.

The private raw snapshot and source paths remain outside `papers-lab`. The public
receipt exposes only counts and hashes.

## Frozen estimator

- Reuse the original frozen feature definitions and frozen M1/M2 parameters.
- Do not tune coefficients, thresholds, feature transformations, or admission
  rules on the new cohort.
- Reconstruct request-rooted candidates and choose one primary episode per parent
  session using the original outcome-blind rule: strongest receipt rank, then
  latest event index, then episode hash.
- Freeze predictions for every selected primary episode before semantic outcome
  adjudication.
- If a harness schema cannot reproduce a required feature, return
  `UNCERTIFIED`; do not impute semantic success.

## Outcomes

Primary outcome: binary operational success on certified episodes, where
`PASS_FIRST` and `RECOVERED_PASS` are success and `FATAL_FAIL` is failure.

Sensitivity outcome: strict semantic task completion, where only `PASS` is
success and `PARTIAL`/`FAIL` are failure. `UNCERTIFIED` semantic outcomes are not
silently converted to failure.

The same outcome ontology and evidence grades used in the original frozen study
apply. No raw transcript text is public.

## Analyses

1. Report M1 and M2 Brier score on all paired certified operational outcomes.
2. Report relative M2 improvement and a 95% paired episode bootstrap interval.
3. Report M2 ECE descriptively with exact denominator; do not use ECE alone as a
   success gate.
4. Report coverage and abstention by harness.
5. Report the number and mean absolute prediction change for episodes affected
   by dependency/recovery features.
6. Repeat the primary comparison separately for Claude and Codex when each
   harness has at least 10 paired certified episodes; otherwise mark the stratum
   underpowered and provide counts only.
7. Repeat the strict semantic-task sensitivity and give it equal prominence.

No significance threshold determines publication. A failure to reproduce the
original direction is a publishable negative result and narrows the method's
portability claim.

## Label repeat

A deterministic nine-record subset (approximately 20%) of the 44 selected
primary episodes will receive a
same-adjudicator, label-blinded repeat. This estimates procedural stability only;
it is not inter-rater or independent validation. Any disagreement is disclosed
and resolved by the predeclared narrower-evidence rule.

## Claim boundary

Permitted if positive: the frozen estimator transfers across two additional log
schemas on a source-external contemporary cohort.

Prohibited regardless of result: independent replication, prospective temporal
validation, organizational prevalence, person/model effects, causal recovery,
semantic task reliability, production guard effectiveness, safety
certification, and aviation-grade assurance.
