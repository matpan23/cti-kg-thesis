#!/usr/bin/env python3
"""
Validazione dei file restituiti dall'Annotatore A (pilot v1.2).

Controlla solo il FORMATO e l'integrita' dei file, non la correttezza
delle decisioni. Non modifica nessun file.

Uso:
  python validate_annotatoreA.py calibration --orig input/CALIBRATION_RESPONSE.json --out output/CALIBRATION_RESPONSE.json
  python validate_annotatoreA.py e1 --orig input/G09_annotation.json --text input/G09.txt --out output/G09_annotation.json
  python validate_annotatoreA.py compare --a fileA.json --b fileB.json [--a ... --b ...]

Il modo "compare" calcola accordo e Cohen's kappa (pooled) tra due serie di
file annotation E1 sullo stesso candidate universe: serve per il controllo
facoltativo di stabilita' (run 1 vs run 2) e, per lo studente, per A vs B.

Exit code 0 = OK, 1 = errori trovati.
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

VALID = {"PRESENT", "ABSENT"}
FROZEN_MENTION_FIELDS = ["candidate_id", "start_char", "end_char_exclusive", "surface", "proposal_source"]
E1_EDITABLE_TOP = {"mentions", "new_mention_proposals", "entity_review_complete",
                   "relation_review_complete", "report_complete", "annotator_notes"}
CAL_EDITABLE_TOP = {"items", "complete", "annotator_notes"}
CAL_EDITABLE_ITEM = {"decision", "notes"}


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


class Report:
    def __init__(self, title):
        self.title = title
        self.errors = []
        self.warnings = []
        self.info = []

    def err(self, msg):
        self.errors.append(msg)

    def warn(self, msg):
        self.warnings.append(msg)

    def done(self):
        print(f"=== {self.title} ===")
        for m in self.info:
            print(f"  {m}")
        for m in self.warnings:
            print(f"  ATTENZIONE: {m}")
        for m in self.errors[:50]:
            print(f"  ERRORE: {m}")
        if len(self.errors) > 50:
            print(f"  ... e altri {len(self.errors) - 50} errori")
        print("  RISULTATO:", "OK" if not self.errors else f"NON VALIDO ({len(self.errors)} errori)")
        return not self.errors


def validate_calibration(orig_path, out_path):
    r = Report(f"CALIBRAZIONE {out_path}")
    orig, out = load_json(orig_path), load_json(out_path)

    for k in set(orig) | set(out):
        if k in CAL_EDITABLE_TOP:
            continue
        if orig.get(k) != out.get(k):
            r.err(f"campo di primo livello '{k}' modificato o mancante")
    if out.get("complete") is not True:
        r.err("'complete' deve essere true")

    oi, ni = orig.get("items", []), out.get("items", [])
    if len(oi) != len(ni):
        r.err(f"numero di item diverso: originale {len(oi)}, restituito {len(ni)}")
    counts = {"PRESENT": 0, "ABSENT": 0}
    for idx, (o, n) in enumerate(zip(oi, ni)):
        cid = o.get("calibration_id")
        if n.get("calibration_id") != cid:
            r.err(f"item {idx + 1}: ordine o calibration_id cambiato ({n.get('calibration_id')} invece di {cid})")
            continue
        for k in set(o) | set(n):
            if k not in CAL_EDITABLE_ITEM and o.get(k) != n.get(k):
                r.err(f"{cid}: campo '{k}' modificato")
        d = n.get("decision")
        if d not in VALID:
            r.err(f"{cid}: decision non valida ({d!r})")
        else:
            counts[d] += 1
    r.info.append(f"item: {len(ni)}  PRESENT: {counts['PRESENT']}  ABSENT: {counts['ABSENT']}")
    return r.done()


def validate_e1(orig_path, text_path, out_path):
    r = Report(f"E1 {out_path}")
    orig, out = load_json(orig_path), load_json(out_path)
    raw = Path(text_path).read_bytes()
    text = raw.decode("utf-8")

    sha = hashlib.sha256(raw).hexdigest()
    if sha != orig.get("document_sha256"):
        r.err("lo SHA-256 del .txt non coincide con document_sha256: testo diverso da quello del pacchetto")

    for k in set(orig) | set(out):
        if k in E1_EDITABLE_TOP:
            continue
        if orig.get(k) != out.get(k):
            r.err(f"campo di primo livello '{k}' modificato o mancante")

    if out.get("entity_review_complete") is not True:
        r.err("entity_review_complete deve essere true")
    if out.get("relation_review_complete") is not False:
        r.err("relation_review_complete deve essere false")
    if out.get("report_complete") is not False:
        r.err("report_complete deve essere false")
    if out.get("relations") not in ([], None) or orig.get("relations") != out.get("relations"):
        r.err("relations deve restare vuoto/invariato (le relazioni non si annotano in E1)")

    om, nm = orig.get("mentions", []), out.get("mentions", [])
    if len(om) != len(nm):
        r.err(f"numero di candidati diverso: originale {len(om)}, restituito {len(nm)}")
    counts = {"PRESENT": 0, "ABSENT": 0}
    notes = 0
    spans = set()
    for idx, (o, n) in enumerate(zip(om, nm)):
        cid = o["candidate_id"]
        spans.add((o["start_char"], o["end_char_exclusive"]))
        for f in FROZEN_MENTION_FIELDS:
            if o.get(f) != n.get(f):
                r.err(f"candidato {idx + 1} ({cid}): campo congelato '{f}' modificato")
        extra = set(n) - set(o)
        if extra:
            r.err(f"{cid}: campi aggiunti non previsti {sorted(extra)}")
        d = n.get("decision")
        if d not in VALID:
            r.err(f"{cid}: decision non valida ({d!r})")
        else:
            counts[d] += 1
        if n.get("notes"):
            notes += 1
        if text[o["start_char"]:o["end_char_exclusive"]] != o["surface"]:
            r.warn(f"{cid}: offset originale non corrisponde alla surface (problema del pacchetto, non dell'annotatore)")

    props = out.get("new_mention_proposals", [])
    if not isinstance(props, list):
        r.err("new_mention_proposals deve essere una lista")
        props = []
    seen = set()
    for i, p in enumerate(props, start=1):
        exp_id = f"N{i:03d}"
        pid = p.get("proposal_local_id")
        if pid != exp_id:
            r.err(f"proposta {i}: proposal_local_id {pid!r}, atteso {exp_id}")
        for f in ["start_char", "end_char_exclusive", "surface"]:
            if f not in p:
                r.err(f"proposta {pid}: manca il campo '{f}'")
        allowed = {"proposal_local_id", "start_char", "end_char_exclusive", "surface", "notes"}
        if set(p) - allowed:
            r.err(f"proposta {pid}: campi non previsti {sorted(set(p) - allowed)} (es. tipi semantici)")
        s, e, surf = p.get("start_char"), p.get("end_char_exclusive"), p.get("surface")
        if not (isinstance(s, int) and isinstance(e, int)) or not (0 <= s < e <= len(text)):
            r.err(f"proposta {pid}: offset non validi ({s}, {e})")
            continue
        if text[s:e] != surf:
            r.err(f"proposta {pid}: text[{s}:{e}] = {text[s:e]!r} ma surface = {surf!r}")
        if (s, e) in spans:
            r.err(f"proposta {pid}: coincide con un candidato gia' esistente ({s}, {e})")
        if (s, e) in seen:
            r.err(f"proposta {pid}: duplicata")
        seen.add((s, e))

    r.info.append(f"candidati: {len(nm)}  PRESENT: {counts['PRESENT']}  ABSENT: {counts['ABSENT']}  "
                  f"con note: {notes}  proposte nuove: {len(props)}")
    return r.done()


def kappa(pairs):
    n = len(pairs)
    if n == 0:
        return None, None
    n11 = sum(1 for a, b in pairs if a == "PRESENT" and b == "PRESENT")
    n00 = sum(1 for a, b in pairs if a == "ABSENT" and b == "ABSENT")
    n10 = sum(1 for a, b in pairs if a == "PRESENT" and b == "ABSENT")
    n01 = sum(1 for a, b in pairs if a == "ABSENT" and b == "PRESENT")
    po = (n11 + n00) / n
    pa, pb = (n11 + n10) / n, (n11 + n01) / n
    pe = pa * pb + (1 - pa) * (1 - pb)
    k = (po - pe) / (1 - pe) if pe < 1 else 1.0
    return po, k


def compare(a_paths, b_paths):
    if len(a_paths) != len(b_paths):
        print("ERRORE: servono lo stesso numero di file --a e --b")
        return False
    pooled = []
    for pa, pb in zip(a_paths, b_paths):
        A, B = load_json(pa), load_json(pb)
        da = {m["candidate_id"]: m["decision"] for m in A["mentions"]}
        db = {m["candidate_id"]: m["decision"] for m in B["mentions"]}
        if set(da) != set(db):
            print(f"ERRORE: {pa} e {pb} non hanno lo stesso candidate universe")
            return False
        pairs = [(da[c], db[c]) for c in da]
        if any(x not in VALID or y not in VALID for x, y in pairs):
            print(f"ERRORE: decisioni non valide in {pa} o {pb}")
            return False
        po, k = kappa(pairs)
        diff = [c for c in da if da[c] != db[c]]
        print(f"{Path(pa).name} vs {Path(pb).name}: N={len(pairs)} accordo={po:.3f} kappa={k:.3f} disaccordi={len(diff)}")
        if diff:
            print("   " + ", ".join(diff))
        pooled += pairs
    po, k = kappa(pooled)
    print(f"POOLED: N={len(pooled)} accordo={po:.3f} kappa={k:.3f}")
    return True


def main():
    try:  # evita errori di stampa su console Windows non UTF-8
        sys.stdout.reconfigure(errors="replace")
    except AttributeError:
        pass
    ap = argparse.ArgumentParser(description="Validazione file Annotatore A, pilot v1.2")
    sub = ap.add_subparsers(dest="mode", required=True)
    c = sub.add_parser("calibration")
    c.add_argument("--orig", required=True)
    c.add_argument("--out", required=True)
    e = sub.add_parser("e1")
    e.add_argument("--orig", required=True)
    e.add_argument("--text", required=True)
    e.add_argument("--out", required=True)
    k = sub.add_parser("compare")
    k.add_argument("--a", action="append", required=True)
    k.add_argument("--b", action="append", required=True)
    args = ap.parse_args()

    try:
        if args.mode == "calibration":
            ok = validate_calibration(args.orig, args.out)
        elif args.mode == "e1":
            ok = validate_e1(args.orig, args.text, args.out)
        else:
            ok = compare(args.a, args.b)
    except (json.JSONDecodeError, UnicodeDecodeError) as ex:
        print(f"ERRORE: file non leggibile come JSON/UTF-8 valido: {ex}")
        ok = False
    except FileNotFoundError as ex:
        print(f"ERRORE: file non trovato: {ex}")
        ok = False
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
