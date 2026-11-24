"""Week 5 — extraction prompt v6.1 (v6 = dev iteration 1, commit 4b95eb1; v6.1 = dev iteration 2) (the single Gate-4 correction allowed by the plan).

Change vs v5.2 (diagnosis in docs/WEEK5_GATE4_V5_2_DIAGNOSIS.md): v5.2 linked many endpoints
that are not entities under the Week 4 annotation guidelines (57% of predicted relations had
an endpoint outside the Gold entity inventory) and routed many entity-entity facts only through
event frames. v6 copies the *task definition* of the annotation guidelines v1.2 (entity
five-question test, relation R1 rules) into the prompt. It contains no Gold report, no Gold
label and no example taken from a Gold report. Output schema and grounding contract are
unchanged from v5.2 (week2_extraction_schema_v5_2.ChunkExtractionOutput).
"""
from week2_extraction_prompt_v5_2 import SYSTEM_PROMPT_V52

ENTITY_RELATION_POLICY_V6 = """

=====================================================================
V6 ENTITY POLICY (overrides any looser reading of the rules above)
=====================================================================
An ENTITY is a concrete referent participating in a CTI fact. For every candidate occurrence
apply these questions in order:

Q1 Document scaffolding? Report title, repeated page header/footer, byline, date metadata,
   section heading, figure/table label or caption, navigation/source URL, IOC section labels
   ("C2s", "Decoy URLs", "MITRE ATT&CK") -> NOT an entity at that occurrence.
Q2 Fragment of a larger identifier at the same occurrence? (part of a URL, the first octets of
   an IP, "India" inside "government of India" when the government is meant, "<Name> group"
   when <Name> alone identifies the actor) -> extract only the minimal COMPLETE identifying span.
Q3 Concrete named referent or formal technical identifier? Named threat actors, malware/tools,
   campaigns, CVE IDs, full hashes, full IPs/domains/URLs (defanged forms included), file names,
   registry keys, named organizations/victims, named products/services used or abused in the
   incident -> ENTITY.
Q4 Only a generic class, capability, technique, data category or concept? ("payload",
   "malicious document", "spear phishing", "credentials", "command and control", "threat actors",
   "victims", "users", "the malware", "the attackers", "RAT" used as a class) -> NOT an entity.
   Test: if another member of the class could replace the phrase without changing a concrete
   referent, it is a concept, not an entity.
Q5 Narrow exception to Q4: an explicit, bounded target/victim sector, organization class,
   geography or named policy/document that the text says is targeted/compromised/associated
   ("the defense sector", "embassies", "UK government departments", "Ukraine") -> ENTITY.
Also NOT entities: dates, isolated numbers, reporting sources that only say how the report learned
something ("According to <Vendor>", "<Vendor> researchers found"), unless the organization is
itself a victim, target, operator or infrastructure owner in the claim.

=====================================================================
V6 RELATION POLICY
=====================================================================
R1. Emit an entity_relation for EVERY pair of entities (as defined above) whose relation is
    explicitly stated inside the same sentence or evidence unit, including relations expressed
    through a verb or action ("APT1 deployed ToolX", "ToolX connects to 1.2.3[.]4",
    "the dropper writes a.dll to C:\\X") -> deployed / connects to / writes to.
    Do NOT express an entity-to-entity fact ONLY as an event with arguments: when two entities
    are linked by an action, ALWAYS also emit the entity_relation (events are optional extras).
R2. Co-occurrence, lists without a stated relation, and links needing another sentence,
    coreference across sentences, inference or external knowledge -> no relation.
R3. Use SEMANTIC direction, not word order: "RasTls.dll is loaded by iassvcs.exe" ->
    subject iassvcs.exe, relation "loads", object RasTls.dll.
R4. relation_label = the shortest natural verb phrase preserving the stated meaning
    ("uses", "targets", "drops", "downloads", "executes", "contacts", "is attributed to",
    "is located in", "is also known as", "exploits"). Never "related to" when the text says more.
R5. Hedged statements ("believed to", "likely", "we assess") and explicit negations are still
    relations; keep the hedge/negation words inside relation_label (e.g. "is likely linked to",
    "does not use").
R6. If one pair supports several distinct explicit relations ("developed and deployed"), emit one
    entity_relation per relation.
R7. Never connect an entity to a concept that failed the entity test; omit such relations.
    Typical NON-entity endpoints to avoid unless the text gives a concrete name/identifier:
    "C2 server", "IP address", "the domain", "zip archive", "payload script", "custom backdoors",
    "organizations", "macros", "registry hive", "configuration file", "the dropper", "the binary".
    Prefer the concrete named endpoint in the same sentence (e.g. the hash, file name, domain,
    malware name) over a generic noun phrase.
R8. Subject and object must be two DIFFERENT entity mentions. Never relate a mention to itself.
R9. Do not turn document scaffolding into relations: titles, captions, table headers and
    "File Info / Filename" style labels are not relation evidence by themselves; a row-local
    relation in an IOC table is allowed only when the row explicitly states it.
"""

SYSTEM_PROMPT_V6 = SYSTEM_PROMPT_V52 + ENTITY_RELATION_POLICY_V6
