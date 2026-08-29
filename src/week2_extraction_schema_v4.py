from __future__ import annotations

from pydantic import BaseModel, Field


class EntityMentionOutput(BaseModel):
    local_id: str = Field(
        description="Unique local identifier within this chunk, e.g. E1."
    )
    surface_form: str = Field(
        description=(
            "Exact entity surface text copied verbatim from ONE numbered evidence unit. "
            "Do not reconstruct text across units."
        )
    )
    mention_unit_id: str = Field(
        description="The single unit ID that contains surface_form exactly, e.g. U007."
    )
    semantic_type: str = Field(
        description=(
            "Concise free-form semantic type inferred only from the supplied evidence units. "
            "No predefined ontology."
        )
    )
    evidence_unit_ids: list[str] = Field(
        description=(
            "One or more contiguous unit IDs that directly ground this mention. "
            "mention_unit_id must be included."
        )
    )
    description: str = Field(
        description="Short description supported directly by the selected evidence units."
    )
    confidence: float = Field(ge=0.0, le=1.0)


class EventMentionOutput(BaseModel):
    local_id: str = Field(
        description="Unique local identifier within this chunk, e.g. EV1."
    )
    trigger_surface: str = Field(
        description=(
            "Exact event/action trigger copied verbatim from ONE numbered evidence unit. "
            "Do not reconstruct text across units."
        )
    )
    mention_unit_id: str = Field(
        description="The single unit ID that contains trigger_surface exactly, e.g. U010."
    )
    event_type: str = Field(
        description=(
            "Concise free-form event/action type inferred only from the supplied evidence units. "
            "No predefined ontology."
        )
    )
    evidence_unit_ids: list[str] = Field(
        description=(
            "One or more contiguous unit IDs that directly ground this event. "
            "mention_unit_id must be included."
        )
    )
    description: str = Field(
        description="Short event description supported directly by the selected evidence units."
    )
    confidence: float = Field(ge=0.0, le=1.0)


class RelationAssertionOutput(BaseModel):
    local_id: str = Field(
        description="Unique local identifier for this relation within the chunk, e.g. R1."
    )
    subject_local_id: str = Field(
        description="local_id of a validated entity/event mention from this same chunk."
    )
    relation_label: str = Field(
        description=(
            "Concise free-form relation phrase supported directly by the selected evidence units. "
            "No predefined relation vocabulary."
        )
    )
    object_local_id: str = Field(
        description="local_id of a validated entity/event mention from this same chunk."
    )
    evidence_unit_ids: list[str] = Field(
        description="One or more contiguous unit IDs that directly support this relation."
    )
    confidence: float = Field(ge=0.0, le=1.0)


class ChunkExtractionOutput(BaseModel):
    entities: list[EntityMentionOutput] = Field(default_factory=list)
    events: list[EventMentionOutput] = Field(default_factory=list)
    relations: list[RelationAssertionOutput] = Field(default_factory=list)
