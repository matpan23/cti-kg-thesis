from __future__ import annotations

from pydantic import BaseModel, Field


class EntityMentionOutput(BaseModel):
    local_id: str = Field(description="Unique local ID within this chunk, e.g. E1.")
    surface_form: str = Field(
        description=(
            "Human-readable entity surface copied from the cited mention units. "
            "Whitespace/newline runs may be rendered as one space when the entity crosses PDF line breaks, "
            "but spelling, punctuation, token order, and content must not be changed."
        )
    )
    mention_unit_ids: list[str] = Field(
        description=(
            "One or more ADJACENT evidence units containing the complete entity surface. "
            "Use multiple units only when the noun phrase is physically split by PDF line wrapping."
        )
    )
    semantic_type: str = Field(
        description=(
            "Concise free-form semantic type explicitly supported by the local evidence. "
            "No predefined ontology; avoid over-specific typing."
        )
    )
    evidence_unit_ids: list[str] = Field(
        description="Evidence units directly supporting this entity mention and its typing."
    )
    confidence: float = Field(ge=0.0, le=1.0)


class EventMentionOutput(BaseModel):
    local_id: str = Field(description="Unique local ID within this chunk, e.g. EV1.")
    trigger_surface: str = Field(
        description=(
            "Human-readable event/action trigger copied from the cited mention units. "
            "Whitespace/newline runs may be rendered as one space only for PDF line wrapping."
        )
    )
    mention_unit_ids: list[str] = Field(
        description=(
            "One or more ADJACENT evidence units containing the complete event trigger. "
            "Usually this should be one unit."
        )
    )
    event_type: str = Field(
        description="Concise free-form event/state type explicitly supported by the evidence."
    )
    evidence_unit_ids: list[str] = Field(
        description="Evidence units directly supporting the event."
    )
    confidence: float = Field(ge=0.0, le=1.0)


class EntityRelationOutput(BaseModel):
    local_id: str = Field(description="Unique local ID within this chunk, e.g. R1.")
    subject_entity_local_id: str = Field(description="local_id of an ENTITY mention only.")
    relation_label: str = Field(
        description="Concise free-form predicate explicitly stated between the two entity mentions."
    )
    object_entity_local_id: str = Field(description="local_id of an ENTITY mention only.")
    evidence_unit_ids: list[str] = Field(
        description=(
            "Evidence units explicitly supporting subject entity -> relation -> object entity. "
            "The final deterministic bounding span must contain both endpoint mention spans."
        )
    )
    confidence: float = Field(ge=0.0, le=1.0)


class EventArgumentOutput(BaseModel):
    local_id: str = Field(description="Unique local ID within this chunk, e.g. A1.")
    event_local_id: str = Field(description="local_id of an EVENT mention only.")
    argument_entity_local_id: str = Field(
        description="local_id of an ENTITY mention filling an explicit role in the event."
    )
    role_label: str = Field(
        description=(
            "Concise FREE-FORM semantic role phrase explicitly supported by the evidence, "
            "e.g. actor, object, target, destination, executor, location. "
            "Examples are illustrative, not a closed vocabulary."
        )
    )
    evidence_unit_ids: list[str] = Field(
        description=(
            "Evidence units explicitly supporting this event argument. "
            "The final deterministic bounding span must contain both event trigger and entity argument."
        )
    )
    confidence: float = Field(ge=0.0, le=1.0)


class ChunkExtractionOutput(BaseModel):
    entities: list[EntityMentionOutput] = Field(default_factory=list)
    events: list[EventMentionOutput] = Field(default_factory=list)
    entity_relations: list[EntityRelationOutput] = Field(default_factory=list)
    event_arguments: list[EventArgumentOutput] = Field(default_factory=list)
