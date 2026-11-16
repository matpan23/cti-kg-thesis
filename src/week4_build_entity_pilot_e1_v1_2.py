from __future__ import annotations
import argparse, json, hashlib, shutil, tempfile, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

REPORTS = {
    "G09":{
        "report_id":"CM:ca7fb7c0312305d20e41bff716082169ff5f5a01",
        "text":"outputs/week4/annotations/pilot_v1/input/G09__CM_ca7fb7c0312305d20e41bff716082169ff5f5a01.txt",
        "base":"outputs/week4/annotations/pilot_v1_1/candidate_universes/entity_base/G09_entity_base_candidates.json"
    },
    "G11":{
        "report_id":"AN:3de01836586fa9b94c0ab55e84ad715b2af4aa3c",
        "text":"outputs/week4/annotations/pilot_v1/input/G11__AN_3de01836586fa9b94c0ab55e84ad715b2af4aa3c.txt",
        "base":"outputs/week4/annotations/pilot_v1_1/candidate_universes/entity_base/G11_entity_base_candidates.json"
    },
    "G24":{
        "report_id":"AN:d3549e1f2aad3cadcae13a201f5291cc3d2eaec6",
        "text":"outputs/week4/annotations/pilot_v1/input/G24__AN_d3549e1f2aad3cadcae13a201f5291cc3d2eaec6.txt",
        "base":"outputs/week4/annotations/pilot_v1_1/candidate_universes/entity_base/G24_entity_base_candidates.json"
    }
}

def sha_text(t): return hashlib.sha256(t.encode("utf-8")).hexdigest()
def canonical_sha(obj):
    b=json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode("utf-8")
    return hashlib.sha256(b).hexdigest()

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--calibration-receipt",
        default="outputs/week4/annotations/calibration_v1_2/calibration_receipt.json")
    ap.add_argument("--output-dir",
        default="outputs/week4/annotations/pilot_v1_2/packages/entity_E1")
    args=ap.parse_args()

    receipt=json.loads((ROOT/args.calibration_receipt).read_text(encoding="utf-8"))
    if not receipt.get("both_pass") or not receipt.get("pilot_v1_2_authorized"):
        raise SystemExit("Calibration not passed by both annotators; pilot v1.2 is blocked.")

    out=ROOT/args.output_dir
    out.mkdir(parents=True,exist_ok=True)

    # Re-version the same frozen GLiNER base candidate content under candidate-universe v1.2.
    universes={}
    texts={}
    for gid,info in REPORTS.items():
        text=(ROOT/info["text"]).read_text(encoding="utf-8")
        old=json.loads((ROOT/info["base"]).read_text(encoding="utf-8"))
        cands=[]
        for c in old["candidates"]:
            cands.append({
                "candidate_id":c["candidate_id"],
                "start_char":c["start_char"],
                "end_char_exclusive":c["end_char_exclusive"],
                "surface":c["surface"],
                "proposal_source":"GLINER"
            })
        uni={
            "universe_version":"week4-iaa-candidate-universe-v1.2",
            "stage":"ENTITY_BASE",
            "gold_id":gid,
            "report_id":info["report_id"],
            "document_sha256":sha_text(text),
            "candidates":cands
        }
        uni["candidate_universe_sha256"]=canonical_sha(uni)
        universes[gid]=uni
        texts[gid]=text

    created={}
    for aid in ["A","B"]:
        zp=out/f"Week4_Pilot_v1_2_Entity_E1_Annotator_{aid}.zip"
        with tempfile.TemporaryDirectory() as td:
            stage=Path(td)/f"Week4_Pilot_v1_2_Entity_E1_Annotator_{aid}"
            stage.mkdir()
            for src in [
                ROOT/"docs"/"WEEK4_SCHEMAFREE_ANNOTATION_GUIDELINES_V1_2.md",
                ROOT/"docs"/"WEEK4_IAA_CANDIDATE_UNIVERSE_V1_2.md"
            ]:
                shutil.copy2(src,stage/src.name)

            for gid,uni in universes.items():
                (stage/f"{gid}.txt").write_bytes(texts[gid].encode("utf-8"))
                (stage/f"{gid}_entity_candidates.json").write_text(
                    json.dumps(uni,indent=2,ensure_ascii=False),encoding="utf-8")
                ann={
                    "protocol_id":"week4-schemafree-annotation-v1.2",
                    "gold_set_id":"week4-gold25-v1",
                    "guideline_version":"week4-schemafree-annotation-v1.2",
                    "candidate_universe_version":"week4-iaa-candidate-universe-v1.2",
                    "annotator_id":aid,
                    "report_id":uni["report_id"],
                    "document_sha256":uni["document_sha256"],
                    "entity_candidate_universe_sha256":uni["candidate_universe_sha256"],
                    "relation_candidate_universe_sha256":None,
                    "mentions":[{
                        "candidate_id":c["candidate_id"],
                        "start_char":c["start_char"],
                        "end_char_exclusive":c["end_char_exclusive"],
                        "surface":c["surface"],
                        "proposal_source":"GLINER",
                        "decision":"UNREVIEWED",
                        "notes":""
                    } for c in uni["candidates"]],
                    "new_mention_proposals":[],
                    "relations":[],
                    "entity_review_complete":False,
                    "relation_review_complete":False,
                    "report_complete":False,
                    "annotator_notes":""
                }
                (stage/f"{gid}_annotation.json").write_text(
                    json.dumps(ann,indent=2,ensure_ascii=False),encoding="utf-8")

            manifest={
                "status":"WEEK4_PILOT_V1_2_ENTITY_E1_PACKAGE_READY",
                "annotator_id":aid,
                "calibration_receipt":args.calibration_receipt,
                "previous_v1_1_decisions_included":False,
                "gliner_labels_exposed":False,
                "gliner_scores_exposed":False,
                "relations_included":False
            }
            (stage/"PACKAGE_MANIFEST.json").write_text(json.dumps(manifest,indent=2),encoding="utf-8")
            with zipfile.ZipFile(zp,"w",zipfile.ZIP_DEFLATED) as z:
                for p in sorted(stage.rglob("*")):
                    if p.is_file(): z.write(p,p.relative_to(stage).as_posix())
        created[aid]=str(zp.relative_to(ROOT)).replace("\\","/")

    print("WEEK4_PILOT_V1_2_ENTITY_E1_PACKAGES_READY")
    print(json.dumps(created,indent=2))

if __name__=="__main__":
    main()
