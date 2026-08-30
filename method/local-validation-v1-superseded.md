# Superseded local validation snapshot v1

The first local Claude/Codex snapshot attempt is not admissible evidence. Before
semantic outcome inspection, a schema audit found that the Codex adapter counted
internal subagent `send_message` calls as production actions and counted injected
role-user context records as human requests. The private v1 snapshot is retained
only for auditability under a `-superseded-schema` directory. No v1 prediction or
outcome result exists.

Version 2 corrects both rules, uses explicit `event_msg:user_message` records for
Codex human requests, excludes collaboration-control calls from production, and
recognizes nested `apply_patch` calls inside Codex exec envelopes. The corrected
rule leaves 22 eligible Claude parents, so v2 freezes a balanced 22+22 cohort.
