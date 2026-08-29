from __future__ import annotations

from pydantic import BaseModel, Field


class EntityMentionOutput(BaseModel):
    local_id: str = Field(
        description="Unique local identifier within this chunk, e.g. E1. It has no semantic meaning."
    )
    surface_form: str = Field(
        description="Exact entity surface text copied verbatim from the chunk."
    )
    semantic_type: str = Field(
        description=(
            "Concise free-form semantic type inferred only from the chunk. "
            "Do not select from a predefined ontology."
        )
    )
    start_char: int = Field(
        description="Zero-based start offset of surface_form relative to the chunk text."
    )
    end_char_exclusive: int = Field(
        description="Zero-based exclusive end offset of surface_form relative to the chunk text."
    )
    description: str = Field(
        description="Short description supported directly by the chunk; no external knowledge."
    )
    confidence: float = Field(
        ge=0.0,
        le=1.0,
        description="Model confidence that this mention is explicitly supported by the chunk.",
    )


class EventMentionOutput(BaseModel):
    local_id: str = Field(
        description="Unique local identifier within this chunk, e.g. EV1. It has no semantic meaning."
    )
    trigger_surface: str = Field(
        description="Exact event/action trigger text copied verbatim from the chunk."
    )
    event_type: str = Field(
        description=(
            "Concise free-form event/action type inferred only from the chunk. "
            "Do not select from a predefined ontology."
        )
    )
    start_char: int = Field(
        description="Zero-based start offset of trigger_surface relative to the chunk text."
    )
    end_char_exclusive: int = Field(
        description="Zero-based exclusive end offset of trigger_surface relative to the chunk text."
    )
    description: str = Field(
        description="Short event description supported directly by the chunk; no external knowledge."
    )
    confidence: float = Field(
        ge=0.0,
        le=1.0,
        description="Model confidence that this event is explicitly supported by the chunk.",
    )


class RelationAssertionOutput(BaseModel):
    local_id: str = Field(
        description="Unique local identifier for this relation within this chunk, e.g. R1."
    )
    subject_local_id: str = Field(
        description="local_id of an entity or event mention extracted in the same chunk."
    )
    relation_label: str = Field(
        description=(
            "Concise free-form relation phrase supported by the evidence. "
            "Do not select from a predefined relation vocabulary."
        )
    )
    object_local_id: str = Field(
        description="local_id of an entity or event mention extracted in the same chunk."
    )
    evidence_start_char: int = Field(
        description="Zero-based start offset of the supporting evidence relative to the chunk."
    )
    evidence_end_char_exclusive: int = Field(
        description="Zero-based exclusive end offset of the supporting evidence relative to the chunk."
    )
    evidence_text: str = Field(
        description="Exact supporting text copied verbatim from the chunk."
    )
    confidence: float = Field(
        ge=0.0,
        le=1.0,
        description="Model confidence that the relation is explicitly supported by the evidence.",
    )


class ChunkExtractionOutput(BaseModel):
    entities: list[EntityMentionOutput] = Field(
        description="Explicit entity mentions found in the chunk. Use an empty list if none."
    )
    events: list[EventMentionOutput] = Field(
        description="Explicit event/action mentions found in the chunk. Use an empty list if none."
    )
    relations: list[RelationAssertionOutput] = Field(
        description=(
            "Explicit relations between extracted local mentions. "
            "Use an empty list if none are directly supported."
        )
    )
