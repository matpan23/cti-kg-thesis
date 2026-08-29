from __future__ import annotations
from pydantic import BaseModel, Field

class EntityMentionOutput(BaseModel):
    local_id: str
    surface_form: str = Field(description="Exact entity surface text copied verbatim from the chunk.")
    semantic_type: str = Field(description="Concise free-form semantic type inferred only from the chunk; no predefined ontology.")
    evidence_text: str = Field(description="Exact contiguous chunk substring containing surface_form and enough local context to ground it.")
    description: str
    confidence: float = Field(ge=0.0, le=1.0)

class EventMentionOutput(BaseModel):
    local_id: str
    trigger_surface: str = Field(description="Exact event/action trigger copied verbatim from the chunk.")
    event_type: str = Field(description="Concise free-form event/action type inferred only from the chunk; no predefined ontology.")
    evidence_text: str = Field(description="Exact contiguous chunk substring containing trigger_surface and grounding the event.")
    description: str
    confidence: float = Field(ge=0.0, le=1.0)

class RelationAssertionOutput(BaseModel):
    local_id: str
    subject_local_id: str
    relation_label: str = Field(description="Concise free-form relation phrase; no predefined relation vocabulary.")
    object_local_id: str
    evidence_text: str = Field(description="Exact contiguous supporting text copied verbatim from the chunk.")
    confidence: float = Field(ge=0.0, le=1.0)

class ChunkExtractionOutput(BaseModel):
    entities: list[EntityMentionOutput]
    events: list[EventMentionOutput]
    relations: list[RelationAssertionOutput]
