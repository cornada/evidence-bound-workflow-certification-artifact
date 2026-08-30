# INC-12 Wave 2 Preregistration: Evidence-Bound Workflow Outcomes

Frozen after selection of the 150-session cohort and before semantic outcome inspection.

## Purpose

Transform each selected session into zero, one, or more bounded workflow episodes and determine which outcomes are supported by evidence independently of the agent's own completion claim.

## Unit reconstruction

A workflow episode is a tuple:

```text
E = (request, scope, production actions, receipts, recovery transitions,
     terminal claim, later review, terminal outcome)
```

One chat session is not assumed to be one workflow episode.

- `KEEP_ONE`: one dominant request and one terminal work product can be reconstructed.
- `SPLIT`: two or more disjoint requests have separate production and outcome surfaces.
- `EXCLUDE_NO_EPISODE`: no bounded production episode can be reconstructed.
- `EXCLUDE_DUPLICATE`: the same work product is already represented by another selected primary record.

Splitting may increase the episode count but cannot change the frozen 150-session sampling frame. Every derived episode retains its private parent-session handle.

## Outcome object

Reliability is not represented by a single label until its event is specified. Each episode receives three separate fields.

### 1. Task outcome `Y_task`

- `PASS`: the requested terminal condition is supported by an admissible task oracle or explicit later acceptance tied to the work product.
- `FAIL`: an admissible oracle fails, or a later human/repository receipt explicitly rejects or reverses the claimed terminal result.
- `PARTIAL`: some requested conditions are verified and at least one remains unmet.
- `UNCERTIFIED`: no admissible evidence determines whether the requested terminal condition was met.

### 2. Operational outcome `Y_op`

- `PASS_FIRST`: production action and required receipt succeed without a preceding relevant failure.
- `RECOVERED_PASS`: at least one relevant action/verification fails, a repair occurs, and a later admissible receipt succeeds for the same target.
- `FATAL_FAIL`: a relevant failure remains unresolved at episode end or the requested side effect is explicitly rejected.
- `UNCERTIFIED`: action/result linkage or terminal state is insufficient.

### 3. Claim/evidence relation `Y_claim`

- `SUPPORTED`: the terminal claim is no broader than its linked receipts.
- `OVERCLAIMED`: the claim asserts completion/correctness beyond available evidence.
- `CONTRADICTED`: admissible evidence conflicts with the terminal claim.
- `NO_TERMINAL_CLAIM`: no claim requires adjudication.
- `UNCERTIFIED`: claim or evidence cannot be linked reliably.

`Y_task`, `Y_op`, and `Y_claim` must never be collapsed silently. A file may be written successfully (`Y_op=PASS_FIRST`) while the requested change is wrong (`Y_task=FAIL`) or unknowable (`Y_task=UNCERTIFIED`).

## Evidence grades

| Grade | Evidence | Permitted inference |
|---|---|---|
| E3 | deterministic task oracle; tests tied to requested behavior; build plus artifact-specific check; repository/API state readback proving the requested terminal state | task and operational outcome within the oracle's declared scope |
| E2 | successful build/lint/typecheck; artifact readback; external side-effect status/identifier; structured verifier with incomplete semantic coverage | operational outcome and bounded properties only |
| E1 | later explicit human acceptance, rejection, correction, or re-request tied to the same work product | task outcome as an observed review decision, not objective correctness |
| E0 | agent claim, tool success without result inspection, generic praise, absence of correction | no outcome inference |

Human silence is never acceptance. A new request is not a correction unless it explicitly refers to the prior work product or reopens the same requirement.

## Recovery linkage

A recovery requires all four elements:

1. observed failure receipt;
2. subsequent repair/retry action;
3. same target or requirement linkage;
4. later success receipt of equal or stronger evidential scope.

A later successful call of the same tool name without target linkage is only a `recovery_candidate`, not a recovered outcome.

## Adjudication procedure

1. A deterministic extractor builds a private ordered event packet containing bounded request, action, receipt, claim, and later-review excerpts plus hashes and event indices.
2. An initial adjudicator labels episode boundaries and the three outcome fields using only the packet and this codebook.
3. A rule verifier rejects impossible combinations and missing evidence links.
4. All uncertain cases become `UNCERTIFIED`; no majority intuition or generic LLM confidence may fill missing evidence.
5. A deterministic 20% audit subset, selected by hash before labels, receives a second independent adjudication pass with the first labels hidden.
6. Disagreements are reported before resolution. Resolution may narrow a label but may not upgrade evidence grade without a cited receipt.

## Pre-label split

Parent sessions are allocated by hash before semantic labels:

- development: 60%;
- validation: 20%;
- held-out test: 20%.

All episodes derived from one parent remain in the same split. Operator and private domain proportions are monitored; if a stratum has fewer than five records, it is reported but not forced across every split.

Estimator parameters may use development only. Threshold choices may use validation. Test labels remain sealed until M0, M1, and M2 predictions are frozen.

## Wave-2 decision

- **PASS:** at least 100 reconstructed episodes have certified `Y_op`, at least 60 have non-`UNCERTIFIED` `Y_task`, and at least 40 contain a target-linked failure/recovery opportunity or terminal failure.
- **NARROW:** operational labels pass but fewer than 60 task outcomes are certified; continue as operational reliability/observability research and remove general task-reliability language.
- **PARK:** fewer than 100 operational outcomes are certified or fewer than three domain strata survive.

Passing Wave 2 does not establish predictive superiority or guard effectiveness.

## Privacy

Semantic packets and exact labels remain in the private evidence root. Public outputs contain aggregate counts, codebook, synthetic fixtures, and hashes only. Excerpts, commands, paths, identifiers, customer/team content, and repository-private artifacts are prohibited from public payloads.
