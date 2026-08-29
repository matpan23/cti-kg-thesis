from __future__ import annotations

from pydantic import BaseModel, Field


class EntityMentionOutput(BaseModel):
    local_id: str = Field(
        description="Unique local identifier within this chunk, e.g. E1."
    )
    surface_form: str = Field(
        description=(
            "Exact noun-like entity/referent surface copied verbatim from ONE numbered "
            "evidence unit. Never reconstruct text across units."
        )
    )
    mention_unit_id: str = Field(
        description="The single evidence unit containing surface_form exactly."
    )
    semantic_type: str = Field(
        description=(
            "Concise free-form semantic type supported by the supplied evidence. "
            "Use the least-specific useful type supported by the text. No predefined ontology."
        )
    )
    evidence_unit_ids: list[str] = Field(
        description=(
            "Evidence units directly supporting this entity typing. "
            "mention_unit_id should be included."
        )
    )
    confidence: float = Field(ge=0.0, le=1.0)


class EventMentionOutput(BaseModel):
    local_id: str = Field(
        description="Unique local identifier within this chunk, e.g. EV1."
    )
    trigger_surface: str = Field(
        description=(
            "Exact event/action trigger copied verbatim from ONE numbered evidence unit. "
            "Never reconstruct text across units."
        )
    )
    mention_unit_id: str = Field(
        description="The single evidence unit containing trigger_surface exactly."
    )
    event_type: str = Field(
        description=(
            "Concise free-form event/action type supported explicitly by the evidence. "
            "No predefined ontology."
        )
    )
    evidence_unit_ids: list[str] = Field(
        description=(
            "Evidence units directly supporting the event. "
            "mention_unit_id should be included."
        )
    )
    confidence: float = Field(ge=0.0, le=1.0)


class RelationAssertionOutput(BaseModel):
    local_id: str = Field(
        description="Unique local identifier within this chunk, e.g. R1."
    )
    subject_local_id: str = Field(
        description="local_id of an entity/event mention extracted from this same chunk."
    )
    relation_label: str = Field(
        description=(
            "Concise free-form predicate that is explicitly stated by the evidence. "
            "Do not infer a relation from co-occurrence."
        )
    )
    object_local_id: str = Field(
        description="local_id of an entity/event mention extracted from this same chunk."
    )
    evidence_unit_ids: list[str] = Field(
        description=(
            "Evidence units that explicitly state subject -> relation -> object. "
            "Both endpoint mentions must occur inside the cited evidence span."
        )
    )
    confidence: float = Field(ge=0.0, le=1.0)


class ChunkExtractionOutput(BaseModel):
    entities: list[EntityMentionOutput] = Field(default_factory=list)
    events: list[EventMentionOutput] = Field(default_factory=list)
    relations: list[RelationAssertionOutput] = Field(default_factory=list)
