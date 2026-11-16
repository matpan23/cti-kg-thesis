# Week 5 â€” Event frame and missing-Gold diagnosis (3-report pilot)

Status: **diagnostic only**. No additional TP, no new F1, Gate4 NOT_ASSESSED.

- Frozen Gold: **169**; signed entity-relation matches **20**; unmatched Gold **149**.
- Original `EVENT_ARGUMENT`: **57**; provisional/verified frames: **41**.
- G09/G11 frames grouped by identical trigger and chunk: **heuristic**, not actual event IDs.
- G24 frames use original LLM `event_local_id`: ID grouping verified, not semantic correctness.
- Suggested Gold IDs are retrieval hints only. They can point to Gold already counted in the 20 entity-relation matches.
- For G09/G11 original raw Week2 outputs are NOT in this package; causal assignment (extraction omission vs grounding rejection) cannot be made.
- G24 raw extraction is available, but overlap of evidence does not imply equivalence or correctness.

Files:
- `event_arguments_57.csv`: every frozen role/argument, traceable by `assertion_id`.
- `event_frames_41.csv`: grouped frames; `frame_identity_basis` distinguishes verified from heuristic.
- `event_frame_gold_hints_top3.csv`: up to three Gold search hints per frame, never approved.
- `event_frame_review_41.csv`: human review queue, initially UNREVIEWED; leave unmodified until instructed.
- `unmatched_gold_149.csv`: Gold assertions without a signed match, with overlap diagnostics and optional cause review fields.
- `summary.json`: auditable counts and explicit non-assessment declarations.

Do not label a missing Gold relation as LLM omission based on these outputs alone.
Do not add EVENT_ARGUMENT counts to 20 TP or put these events directly into the Week5 F1.

Example: G11 event `used`, actor APT15, tool RemoteExec; the event frame may semantically express a Gold `uses` fact, but that Gold assertion already has an approved ENTITY_RELATION match. Double-counting it is prohibited.

For an actual event-based evaluation, develop and freeze a frame-to-relation conversion/adjudication protocol and use independent Gold reports. Baselines must be evaluated under the same scope.

