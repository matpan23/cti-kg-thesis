from __future__ import annotations

from pydantic import BaseModel, Field


class EntityMentionOutput(BaseModel):
    local_id: str = Field(description="Unique local ID within this chunk, e.g. E1.")
    surface_form: str = Field(
        description="Exact noun-like entity/referent surface copied verbatim from ONE evidence unit."
    )
    mention_unit_id: str = Field(
        description="The one evidence unit containing surface_form exactly."
    )
    semantic_type: str = Field(
        description=(
            "Concise free-form semantic type supported by the text. "
            "No predefined ontology; avoid over-specific typing."
        )
    )
    evidence_unit_ids: list[str] = Field(
        description="Evidence units directly supporting the mention and its typing."
    )
    confidence: float = Field(ge=0.0, le=1.0)


class EventMentionOutput(BaseModel):
    local_id: str = Field(description="Unique local ID within this chunk, e.g. EV1.")
    trigger_surface: str = Field(
        description="Exact event/action trigger copied verbatim from ONE evidence unit."
    )
    mention_unit_id: str = Field(
        description="The one evidence unit containing trigger_surface exactly."
    )
    event_type: str = Field(
        description=(
            "Concise free-form event/state type explicitly supported by the evidence. "
            "No predefined ontology."
        )
    )
    evidence_unit_ids: list[str] = Field(
        description="Evidence units directly supporting the event."
    )
    confidence: float = Field(ge=0.0, le=1.0)


class EntityRelationOutput(BaseModel):
    local_id: str = Field(description="Unique local ID within this chunk, e.g. R1.")
    subject_entity_local_id: str = Field(
        description="local_id of an ENTITY mention only."
    )
    relation_label: str = Field(
        description=(
            "Concise free-form predicate explicitly stated between the two entity mentions. "
            "No predefined relation vocabulary."
        )
    )
    object_entity_local_id: str = Field(
        description="local_id of an ENTITY mention only."
    )
    evidence_unit_ids: list[str] = Field(
        description=(
            "Evidence units explicitly supporting subject-entity -> relation -> object-entity. "
            "Both endpoint surfaces must occur inside this evidence span."
        )
    )
    confidence: float = Field(ge=0.0, le=1.0)


class EventArgumentOutput(BaseModel):
    local_id: str = Field(description="Unique local ID within this chunk, e.g. A1.")
    event_local_id: str = Field(
        description="local_id of an EVENT mention only."
    )
    argument_entity_local_id: str = Field(
        description="local_id of an ENTITY mention filling an explicit role in the event."
    )
    role_label: str = Field(
        description=(
            "Concise FREE-FORM semantic role phrase explicitly supported by the evidence, "
            "for example 'actor', 'object', 'target', 'destination', or another role warranted by the text. "
            "These examples are illustrative only; there is no predefined role vocabulary."
        )
    )
    evidence_unit_ids: list[str] = Field(
        description=(
            "Evidence units explicitly supporting that this entity participates in this event "
            "with the stated role. The event trigger and argument entity surface must both fall "
            "inside the cited evidence span."
        )
    )
    confidence: float = Field(ge=0.0, le=1.0)


class ChunkExtractionOutput(BaseModel):
    entities: list[EntityMentionOutput] = Field(default_factory=list)
    events: list[EventMentionOutput] = Field(default_factory=list)
    entity_relations: list[EntityRelationOutput] = Field(default_factory=list)
    event_arguments: list[EventArgumentOutput] = Field(default_factory=list)
