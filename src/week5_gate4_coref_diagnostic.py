"""Week 5 secondary diagnostic (engineer request #3): predicted relations whose endpoint is an anaphoric
expression, i.e. a pair that can only be right through coreference resolution.

Anaphoric endpoint (fixed before counting): the whole surface is a pronoun (it, they, ...), or a definite /
demonstrative description of <= 3 words ending in a generic CTI head noun ("the group", "this backdoor",
"the threat actor", "these attackers"). Counted over all predicted relations and over pair-detection
matches/errors of the official A_OR_B run. Also counts relations with an endpoint located outside the evidence span (implicit coreference:
the model writes the antecedent name). Cross-evidence-unit pairs come from week5_gate4_endpoint_diagnosis.py.
"""
import csv, re, sys, collections, json
PRON = re.compile(r"^(it|its|they|them|their|this|that|these|those|he|she|which|who)$", re.I)
HEAD = r"(group|groups|actor|actors|threat actor|attacker|attackers|adversary|adversaries|operators?|gang|crew|malware|backdoor|trojan|rat|implant|loader|dropper|payload|sample|samples|variant|tool|tools|family|ransomware|campaign|operation|activity|infrastructure|server|domain|file|binary|executable|script|exploit|vulnerability)"
DEF = re.compile(rf"^(the|this|that|these|those|such|said)\s+(\w+\s+){{0,2}}{HEAD}$", re.I)
def anaphoric(s): s = " ".join(s.split()); return bool(PRON.match(s) or DEF.match(s))
sysname = sys.argv[1] if len(sys.argv) > 1 else "thesis_pipeline_v6_1_os_dedup"
res = sys.argv[2] if len(sys.argv) > 2 else "THESIS_PIPELINE_V6_1_OS_DEDUP__A_OR_B"
P = list(csv.DictReader(open(f"outputs/week5/gold25-v2_1/predictions/{sysname}/pred_relations.csv", encoding="utf-8-sig")))
ids = lambda f: {r.get("prediction_id") or r.get("assertion_id") for r in csv.DictReader(open(f"outputs/week5/gold25-v2_1/results/{res}/{f}", encoding="utf-8-sig"))}
match = ids("pair_detection_matches.csv")
ana = [p for p in P if anaphoric(p["subject_surface"]) or anaphoric(p["object_surface"])]
out = {"system": sysname, "predicted_relations": len(P), "anaphoric_endpoint": len(ana),
       "anaphoric_share": round(len(ana) / len(P), 4),
       "anaphoric_among_pair_matches": sum(1 for p in ana if p["assertion_id"] in match),
       "pair_matches_total": len(match & {p["assertion_id"] for p in P}),
       "examples": collections.Counter(s for p in ana for s in (p["subject_surface"], p["object_surface"]) if anaphoric(s)).most_common(15)}
# Implicit coreference: the model names the antecedent, but that endpoint lies outside the relation's evidence span.
def outside(p, side):
    a, b = int(p[f"{side}_start_char"]), int(p[f"{side}_end_char_exclusive"])
    return a < int(p["evidence_start_char"]) or b > int(p["evidence_end_char_exclusive"])
imp = [p for p in P if outside(p, "subject") or outside(p, "object")]
out["endpoint_outside_evidence"] = len(imp)
out["endpoint_outside_evidence_share"] = round(len(imp) / len(P), 4)
out["endpoint_outside_evidence_among_pair_matches"] = sum(1 for p in imp if p["assertion_id"] in match)
out["pair_precision_inside_vs_outside"] = {
    "inside": round(sum(1 for p in P if p not in imp and p["assertion_id"] in match) / max(1, len(P) - len(imp)), 4),
    "outside": round(out["endpoint_outside_evidence_among_pair_matches"] / max(1, len(imp)), 4)}
print(json.dumps(out, indent=1))
json.dump(out, open(f"outputs/week5/gold25-v2_1/results/{res}/coref_diagnostic.json", "w", encoding="utf-8"), indent=1)

# Relations removed BEFORE evaluation by the validators (v6.1 Gold25 run): these are where
# cross-unit and coreference-dependent relations end up.
def rejection_breakdown(root="outputs/week5/extraction_v6/gold25"):
    cat = collections.Counter()
    for stage in ("raw", "grounding_r2"):
        for r in csv.DictReader(open(f"{root}/{stage}/item_rejections.csv", encoding="utf-8-sig")):
            if r["item_kind"] != "entity_relation": continue
            x = r["reason"]
            if "evidence span does not contain" in x: k = "endpoint_outside_evidence_span (coreference-dependent)"
            elif "endpoint closure would add" in x: k = "endpoints_span_more_than_2_evidence_units (cross-unit)"
            elif "was not accepted" in x: k = "endpoint_mention_rejected"
            else: k = "other"
            cat[(stage, k)] += 1
    return {f"{s}:{k}": v for (s, k), v in sorted(cat.items())}
if sysname.startswith("thesis_pipeline_v6_1"):
    rb = rejection_breakdown(); print(json.dumps(rb, indent=1))
    out["validator_rejections_entity_relation"] = rb
    json.dump(out, open(f"outputs/week5/gold25-v2_1/results/{res}/coref_diagnostic.json", "w", encoding="utf-8"), indent=1)
