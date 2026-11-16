# Week 2 â€” V5.2 + Grounding R1 Manual QA

This is the final engineering QA of the 30-chunk challenge before any 310-chunk Test20 run.

It makes zero Azure calls.

## Sample

85 accepted items:

- 20 EntityMention
- 15 EventMention
- 25 EntityRelation
- 25 EventArgument

The sample deliberately oversamples:

- mentions recovered through adjacent-unit expansion;
- PDF ligature-normalized mentions;
- assertions whose evidence was recovered via `LOCAL_ENDPOINT_CLOSURE`.

This challenge QA is not a corpus-wide accuracy estimate and is not the Week-4 gold set.

## Problem chunks

All `INVALID` and `VALID_EMPTY` chunks are exported separately.

For `review_status_expected`, mark:

- YES = the final status is reasonable under the conservative pipeline;
- NO = the chunk contains clearly extractable information and the status reflects an unwanted omission/failure;
- UNCERTAIN = the text is ambiguous.

## QA labels

Use only YES / NO / UNCERTAIN.

### Entity/Event

- `review_grounding_ok`: is the mention/trigger really supported by the quoted original evidence?
- `review_semantic_label_ok`: is the free-form type/event label faithful to the evidence?
- `review_assertion_supported`: leave blank.
- `review_overall_ok`: YES only if the item should enter the immutable evidence layer.

### EntityRelation

- `review_grounding_ok`: are both endpoint mentions and evidence grounded?
- `review_semantic_label_ok`: is the relation phrase faithful?
- `review_assertion_supported`: does the evidence explicitly support subject -> relation -> object?
- `review_overall_ok`: YES only if the assertion should enter the evidence graph.

### EventArgument

- `review_grounding_ok`: are event trigger, argument mention, and evidence grounded?
- `review_semantic_label_ok`: is the role label faithful?
- `review_assertion_supported`: does the evidence explicitly support that entity in that event role?
- `review_overall_ok`: YES only if the event-role assertion should enter the evidence graph.

## Run

```powershell
python src/week2_prepare_v5_2_r1_manual_qa.py `
  --config configs/week2_v5_2_r1_manual_qa.yaml
```

Expected:

`WEEK2_V5_2_R1_MANUAL_QA_PREPARE_OK`

Do not run the 310-chunk V5.2 config until this QA is reviewed.
