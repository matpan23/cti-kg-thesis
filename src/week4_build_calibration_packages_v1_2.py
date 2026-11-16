from __future__ import annotations
import argparse, json, shutil, tempfile, zipfile, hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def sha256_file(p: Path):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--output-dir", default="outputs/week4/annotations/calibration_v1_2/packages")
    args = ap.parse_args()

    public = json.loads((ROOT/"configs"/"week4_calibration_set_v1_2.json").read_text(encoding="utf-8"))
    out = ROOT/args.output_dir
    out.mkdir(parents=True, exist_ok=True)

    created = {}
    for aid in ["A","B"]:
        zp = out/f"Week4_Calibration_v1_2_Annotator_{aid}.zip"
        with tempfile.TemporaryDirectory() as td:
            stage = Path(td)/f"Week4_Calibration_v1_2_Annotator_{aid}"
            stage.mkdir()
            for src in [
                ROOT/"docs"/"WEEK4_SCHEMAFREE_ANNOTATION_GUIDELINES_V1_2.md",
                ROOT/"docs"/"WEEK4_V1_2_CALIBRATION_GUIDE.md",
            ]:
                shutil.copy2(src, stage/src.name)

            resp = dict(public)
            resp["annotator_id"] = aid
            (stage/"CALIBRATION_RESPONSE.json").write_text(
                json.dumps(resp, indent=2, ensure_ascii=False), encoding="utf-8"
            )
            manifest = {
                "status":"WEEK4_CALIBRATION_V1_2_PACKAGE_READY",
                "calibration_id":"week4-calibration-v1.2",
                "annotator_id":aid,
                "answer_key_included":False,
                "items":24
            }
            (stage/"PACKAGE_MANIFEST.json").write_text(json.dumps(manifest,indent=2),encoding="utf-8")

            with zipfile.ZipFile(zp,"w",zipfile.ZIP_DEFLATED) as z:
                for p in sorted(stage.rglob("*")):
                    if p.is_file():
                        z.write(p,p.relative_to(stage).as_posix())
        created[aid] = {"path":str(zp.relative_to(ROOT)).replace("\\","/"),"sha256":sha256_file(zp)}

    receipt = {
        "status":"WEEK4_CALIBRATION_V1_2_PACKAGES_READY",
        "packages":created,
        "answer_key_exposed":False
    }
    (out/"package_receipt.json").write_text(json.dumps(receipt,indent=2),encoding="utf-8")
    print("WEEK4_CALIBRATION_V1_2_PACKAGES_READY")
    print(json.dumps(receipt,indent=2))

if __name__ == "__main__":
    main()
