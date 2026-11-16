from __future__ import annotations
import argparse
import hashlib
import json
import re
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

PACKAGES_DIR = ROOT / "outputs/week4/week4a/annotations/gold25_remaining22_v1_2/packages/entity_E1"
OUT_DIR = PACKAGES_DIR / "ai_batches_v1_2"

SOURCE = {
    "A": PACKAGES_DIR / "Week4_Gold25_Remaining22_v1_2_Entity_E1_Annotator_A.zip",
    "B": PACKAGES_DIR / "Week4_Gold25_Remaining22_v1_2_Entity_E1_Annotator_B.zip",
}

# 22 report, 4 lotti da 5–6, bilanciati sul numero di candidati GLiNER.
BATCHES = {
    "L1": ["G22", "G05", "G18", "G08", "G02", "G23"],  # 1339
    "L2": ["G16", "G10", "G03", "G25", "G06", "G07"],  # 1374
    "L3": ["G14", "G21", "G19", "G17", "G13"],         # 1340
    "L4": ["G20", "G12", "G04", "G15", "G01"],         # 1253
}

EXPECTED_COUNTS = {
    "G01":157, "G02":89, "G03":214, "G04":253, "G05":258, "G06":81,
    "G07":49, "G08":117, "G10":262, "G12":296, "G13":58, "G14":575,
    "G15":200, "G16":628, "G17":190, "G18":237, "G19":245, "G20":347,
    "G21":272, "G22":629, "G23":9, "G25":140,
}

INSTRUCTIONS = """# ISTRUZIONI — E1 GOLD SET v1.2 — ANNOTATORE IA

## Vincoli metodologici
- Lavora su UN SOLO report per conversazione/sessione.
- Per il report successivo usa una nuova sessione senza memoria della precedente.
- Non vedere e non chiedere mai le decisioni dell'altro annotatore.
- Non usare web, MITRE, STIX, Malpedia, conoscenza esterna o altri file del progetto.
- Usa esclusivamente:
  1. WEEK4_SCHEMAFREE_ANNOTATION_GUIDELINES_V1_2.md
  2. il file Gxx.txt
  3. Gxx_entity_candidates.json
  4. Gxx_annotation.json
- Non assegnare tipi semantici.
- Non annotare relazioni durante E1.
- GLiNER ha solo proposto i candidati: ogni candidato va deciso indipendentemente.

## Compito
Per OGNI elemento di `mentions` nel file Gxx_annotation.json:
- sostituisci `UNREVIEWED` con `PRESENT` oppure `ABSENT`;
- NON modificare candidate_id, offset, surface o proposal_source;
- usa `notes` solo se utile a motivare un dubbio.

Leggi l'intero report. Se trovi una mention valida non proposta da GLiNER, aggiungila a
`new_mention_proposals` usando gli offset assoluti e la surface esatta secondo le guidelines.

Alla fine:
- `entity_review_complete = true`;
- lascia `relation_review_complete = false`;
- lascia `relations = []`;
- `report_complete = false` perché E1 non chiude l'intero protocollo.

## Output
Restituisci SOLTANTO il file Gxx_annotation.json completo e valido.
Non aggiungere spiegazioni fuori dal JSON.
Non omettere candidati.
"""

PROMPT = """Devi eseguire la fase E1 del gold set schema-free CTI v1.2.

Leggi prima `WEEK4_SCHEMAFREE_ANNOTATION_GUIDELINES_V1_2.md`, poi l'intero report `{gid}.txt`.
Usa `{gid}_entity_candidates.json` come universo comune dei candidati e compila
`{gid}_annotation.json`.

Valuta TUTTI i {n} candidati PRESENT/ABSENT seguendo esclusivamente le guidelines.
Non usare conoscenza esterna. Se nel testo trovi mention valide mancanti, inseriscile in
`new_mention_proposals` con span assoluto esatto.

Preserva tutti i campi congelati e restituisci esclusivamente il JSON completo.
"""

def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

def choose_member(names, basename):
    matches = [n for n in names if Path(n).name == basename]
    if len(matches) != 1:
        raise RuntimeError(f"Expected exactly one {basename}, found {matches}")
    return matches[0]

def validate_source(zf: zipfile.ZipFile, annotator: str):
    names = zf.namelist()
    gids = set()
    total = 0
    for gid, expected in EXPECTED_COUNTS.items():
        ann_name = choose_member(names, f"{gid}_annotation.json")
        obj = json.loads(zf.read(ann_name).decode("utf-8-sig"))
        if obj.get("annotator_id") != annotator:
            raise RuntimeError(f"{gid}: annotator_id={obj.get('annotator_id')} expected {annotator}")
        mentions = obj.get("mentions", [])
        if len(mentions) != expected:
            raise RuntimeError(f"{gid}: candidates={len(mentions)} expected={expected}")
        if any(m.get("decision") != "UNREVIEWED" for m in mentions):
            raise RuntimeError(f"{gid}: source package contains already-reviewed decisions")
        gids.add(gid)
        total += len(mentions)
    if total != 5306:
        raise RuntimeError(f"Total candidates={total}, expected 5306")
    return names

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", action="store_true", required=True)
    args = ap.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    overall = {"status":"AI_BATCHES_READY", "batches":{}, "total_reports":22, "total_candidates":5306}

    for annotator in ["A", "B"]:
        src = SOURCE[annotator]
        if not src.exists():
            raise FileNotFoundError(src)

        with zipfile.ZipFile(src, "r") as zf:
            names = validate_source(zf, annotator)
            guide = choose_member(names, "WEEK4_SCHEMAFREE_ANNOTATION_GUIDELINES_V1_2.md")

            for batch_id, gids in BATCHES.items():
                outzip = OUT_DIR / f"ANNOTATORE_{annotator}_{batch_id}_E1_v1_2.zip"
                batch_manifest = {
                    "annotator_id": annotator,
                    "batch_id": batch_id,
                    "protocol": "week4-schemafree-annotation-v1.2",
                    "reports": [],
                    "instructions": "Ogni report deve essere annotato in una sessione IA separata e senza memoria."
                }

                with zipfile.ZipFile(outzip, "w", zipfile.ZIP_DEFLATED) as oz:
                    oz.writestr("ISTRUZIONI_ANNOTATORE_IA_E1_V1_2.md", INSTRUCTIONS)
                    oz.writestr("WEEK4_SCHEMAFREE_ANNOTATION_GUIDELINES_V1_2.md", zf.read(guide))

                    for gid in gids:
                        n = EXPECTED_COUNTS[gid]
                        txt = choose_member(names, f"{gid}.txt")
                        cand = choose_member(names, f"{gid}_entity_candidates.json")
                        ann = choose_member(names, f"{gid}_annotation.json")

                        folder = f"{gid}/"
                        oz.writestr(folder + f"{gid}.txt", zf.read(txt))
                        oz.writestr(folder + f"{gid}_entity_candidates.json", zf.read(cand))
                        oz.writestr(folder + f"{gid}_annotation.json", zf.read(ann))
                        oz.writestr(folder + f"PROMPT_{gid}.txt", PROMPT.format(gid=gid, n=n))

                        batch_manifest["reports"].append({
                            "gold_id": gid,
                            "candidate_count": n
                        })

                    batch_manifest["candidate_count"] = sum(EXPECTED_COUNTS[g] for g in gids)
                    oz.writestr(
                        "BATCH_MANIFEST.json",
                        json.dumps(batch_manifest, indent=2, ensure_ascii=False)
                    )

                digest = sha256_bytes(outzip.read_bytes())
                overall["batches"][f"{annotator}_{batch_id}"] = {
                    "file": str(outzip.relative_to(ROOT)).replace("\\","/"),
                    "reports": gids,
                    "candidate_count": sum(EXPECTED_COUNTS[g] for g in gids),
                    "sha256": digest
                }
                print(
                    f"{annotator} {batch_id}: reports={len(gids)} "
                    f"candidates={sum(EXPECTED_COUNTS[g] for g in gids)} -> {outzip.name}"
                )

    manifest = OUT_DIR / "ai_batches_manifest.json"
    manifest.write_text(json.dumps(overall, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nPASS: creati 8 pacchetti in {OUT_DIR}")
    print(f"Manifest: {manifest}")

if __name__ == "__main__":
    main()
