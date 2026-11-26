"""Week 11 — A1 (eval spec v2.1 §9): closed-schema extraction on Gold25 with the same model, chunks and runner as v6.1.

Only two things change vs v6.1: (1) the output schema, where semantic_type and relation_label become closed
vocabularies taken from STIX 2.1 (object types and relationship types), and events/event arguments are not emitted
(STIX has no event object); (2) a closed-schema block appended to the frozen v6.1 system prompt that overrides the
free-form instructions. Entity test, relation rules R1-R3/R6-R9 and the grounding contract are unchanged.
The frozen runner week5_schemafree_extraction_v6.py is used unchanged; its prompt and schema globals are replaced.
Usage (Windows): python src/week11_a1_closed_schema.py --config configs/week11_a1_closed_gold25.yaml
"""
from __future__ import annotations
from typing import Literal
from pydantic import BaseModel, Field
import week5_schemafree_extraction_v6 as R
from week5_extraction_prompt_v6 import SYSTEM_PROMPT_V6
from week2_extraction_schema_v5_2 import EntityMentionOutput, EntityRelationOutput, EventMentionOutput, EventArgumentOutput

# STIX 2.1 domain objects (SDO) + the cyber-observable types (SCO) relevant to CTI text; hyphens kept as in STIX.
STIX_TYPES = ("threat-actor", "intrusion-set", "campaign", "malware", "tool", "vulnerability", "attack-pattern",
              "identity", "location", "infrastructure", "indicator", "course-of-action", "software",
              "domain-name", "ipv4-addr", "ipv6-addr", "url", "email-addr", "file", "directory",
              "windows-registry-key", "process", "mutex", "autonomous-system", "user-account", "x509-certificate")
# STIX 2.1 relationship types (SRO common + object-specific), written with spaces instead of hyphens so that the
# frozen predicate normaliser reads them as words. No alias relation exists in STIX (aliases are a property).
STIX_RELATIONS = ("uses", "targets", "attributed to", "indicates", "exploits", "delivers", "drops", "downloads",
                  "communicates with", "beacons to", "exfiltrates to", "variant of", "located at", "originates from",
                  "authored by", "owns", "hosts", "compromises", "impersonates", "controls", "has", "consists of",
                  "based on", "resolves to", "belongs to", "investigates", "mitigates", "remediates", "avoids",
                  "characterizes", "analysis of", "related to", "derived from", "duplicate of")
StixType = Literal[STIX_TYPES]
StixRel = Literal[STIX_RELATIONS]

# The closed classes INHERIT the frozen v5.2/v6.1 classes, so every field description (part of the prompt through the
# structured-output schema) is identical; only the two vocabulary fields are overridden.
class ClosedEntity(EntityMentionOutput):
    semantic_type: StixType = Field(description="STIX 2.1 object type of the entity. Closed vocabulary.")

class ClosedRelation(EntityRelationOutput):
    relation_label: StixRel = Field(
        description="STIX 2.1 relationship type explicitly stated between the two entity mentions. Closed vocabulary.")

class ClosedChunkExtractionOutput(BaseModel):
    entities: list[ClosedEntity] = Field(default_factory=list)
    events: list[EventMentionOutput] = Field(default_factory=list, description="Always empty in the closed schema.")
    entity_relations: list[ClosedRelation] = Field(default_factory=list)
    event_arguments: list[EventArgumentOutput] = Field(default_factory=list, description="Always empty in the closed schema.")

CLOSED_BLOCK = f"""

=====================================================================
CLOSED-SCHEMA OVERRIDE (A1). This block REPLACES every instruction above that says types, relation labels,
events or roles are free-form. Everything else above (entity test Q1-Q5, relation rules R1-R3 and R6-R9,
mention/evidence unit contract) still applies.
=====================================================================
C1. semantic_type MUST be one of these STIX 2.1 object types: {", ".join(STIX_TYPES)}.
    Named threat groups -> intrusion-set (or threat-actor when the text describes the people/individuals);
    sectors, organizations and organization classes -> identity; countries/regions/cities -> location;
    commercial products and services -> software (or infrastructure when used as attack infrastructure);
    hashes and file names -> file; CVE IDs -> vulnerability.
    If an entity that passes the entity test fits none of these types, do NOT extract it.
C2. relation_label MUST be one of these STIX 2.1 relationship types: {", ".join(STIX_RELATIONS)}.
    Map the stated relation to the closest type, keeping STIX direction (e.g. "X is attributed to Y" ->
    X attributed to Y; "iassvcs.exe loads RasTls.dll" -> uses or has, whichever the text supports).
    Use "related to" only when the text explicitly states a link that no other type expresses.
    Rule R4 and R5 above are replaced: hedges are dropped from the label (the relation is still emitted);
    explicitly NEGATED relations are NOT emitted, because STIX relationships cannot express negation.
    There is no alias relationship in STIX: for "also known as" statements use "related to" only if no other
    type applies.
C3. Do NOT emit events or event_arguments: return both lists empty. Express entity-to-entity facts only as
    entity_relations.
"""
CLOSED_SYSTEM = SYSTEM_PROMPT_V6 + CLOSED_BLOCK

R.SYSTEM_PROMPT_V6 = CLOSED_SYSTEM
R.ChunkExtractionOutput = ClosedChunkExtractionOutput

if __name__ == "__main__":
    R.main()
