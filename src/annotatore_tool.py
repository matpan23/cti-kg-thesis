#!/usr/bin/env python3
"""
Strumento locale per l'Annotatore A (pilot v1.2, fase E1).

Fa tutta la parte meccanica, cosi' Claude puo' lavorare in una chat in
incognito senza eseguire codice e occuparsi solo delle decisioni.

Va lanciato dalla cartella principale del pilot, che deve contenere:
  input\\pilot\\   (contenuto dello zip del pilot)
  lavoro\\  output\\  log\\   (vengono create se mancano)

Comandi:
  python annotatore_tool.py prepara    G09
      Verifica SHA-256 e offset del pacchetto e crea lavoro\\G09_contesti.txt
      (il file da allegare a Claude insieme al report e alle linee guida).

  python annotatore_tool.py costruisci G09
      Legge lavoro\\G09_decisioni.jsonl e lavoro\\G09_proposte.jsonl (le righe
      copiate dalla chat), controlla che non manchi nulla, calcola gli offset
      delle mention proposte e scrive:
        output\\G09_annotation.json   (file da consegnare)
        log\\G09_rationale.csv        (motivazioni, per il repository)
      Alla fine esegue la stessa validazione di validate_annotatoreA.py.

Non modifica mai i file in input\\pilot\\.
"""
import csv
import hashlib
import json
import sys
from pathlib import Path

BLOCK = 40
CTX = 200
VALID = {"PRESENT", "ABSENT"}
BASE = Path.cwd()
INP = BASE / "input" / "pilot"
WORK = BASE / "lavoro"
OUT = BASE / "output"
LOG = BASE / "log"


def die(msg):
    print(f"ERRORE: {msg}")
    sys.exit(1)


def load_pkg(rep):
    txt_p, ann_p = INP / f"{rep}.txt", INP / f"{rep}_annotation.json"
    for p in (txt_p, ann_p):
        if not p.exists():
            die(f"non trovo {p}. Lancia il comando dalla cartella principale del pilot "
                f"e controlla che lo zip sia estratto in input\\pilot\\")
    raw = txt_p.read_bytes()
    ann = json.loads(ann_p.read_text(encoding="utf-8"))
    return raw, raw.decode("utf-8"), ann


def check_pkg(rep, raw, text, ann):
    ok = True
    sha = hashlib.sha256(raw).hexdigest()
    if sha == ann.get("document_sha256"):
        print("  SHA-256 del testo: OK")
    else:
        print("  SHA-256 del testo: NON COINCIDE con document_sha256")
        ok = False
    bad = [m["candidate_id"] for m in ann["mentions"]
           if text[m["start_char"]:m["end_char_exclusive"]] != m["surface"]]
    if bad:
        print(f"  offset: {len(bad)} candidati non corrispondono al testo: {', '.join(bad[:10])}")
        ok = False
    else:
        print(f"  offset: OK su tutti i {len(ann['mentions'])} candidati")
    return ok


def cmd_prepara(rep):
    print(f"=== PREPARA {rep} ===")
    raw, text, ann = load_pkg(rep)
    if not check_pkg(rep, raw, text, ann):
        die("il pacchetto non e' coerente: fermati e avvisa lo studente")
    WORK.mkdir(exist_ok=True)
    ms = ann["mentions"]
    n = len(ms)
    out = WORK / f"{rep}_contesti.txt"
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write(f"CONTESTI DEI CANDIDATI - report {rep} - {n} candidati\n")
        f.write("Ogni candidato e' marcato con ⟦ ⟧ nel suo contesto "
                f"({CTX} caratteri prima e dopo, testo identico a {rep}.txt).\n\n")
        for i, m in enumerate(ms):
            if i % BLOCK == 0:
                b = i // BLOCK + 1
                f.write(f"\n########## BLOCCO {b} (candidati {i + 1}-{min(i + BLOCK, n)}) ##########\n\n")
            s, e = m["start_char"], m["end_char_exclusive"]
            line = text.count("\n", 0, s) + 1
            ctx = text[max(0, s - CTX):s] + "⟦" + text[s:e] + "⟧" + text[e:e + CTX]
            f.write(f"===== [{i + 1}/{n}] {m['candidate_id']} | riga {line} | surface: {json.dumps(m['surface'], ensure_ascii=False)}\n")
            f.write(ctx + "\n\n")
    blocks = (n + BLOCK - 1) // BLOCK
    print(f"  creato {out}")
    print(f"  candidati: {n}  blocchi da {BLOCK}: {blocks}")
    print(f"RISULTATO: OK - allega a Claude: linee guida, input\\pilot\\{rep}.txt, lavoro\\{rep}_contesti.txt")


def read_jsonl(path, required):
    rows, errors = [], []
    if not path.exists():
        return None, [f"file {path} non trovato"]
    for no, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), start=1):
        s = line.strip()
        if not s or s.startswith("```") or s.startswith("#"):
            continue
        try:
            obj = json.loads(s)
        except json.JSONDecodeError:
            errors.append(f"{path.name} riga {no}: non e' JSON valido: {s[:80]}")
            continue
        if not isinstance(obj, dict):
            errors.append(f"{path.name} riga {no}: non e' un oggetto JSON")
            continue
        miss = [k for k in required if k not in obj]
        if miss:
            errors.append(f"{path.name} riga {no}: mancano i campi {miss}")
            continue
        rows.append(obj)
    return rows, errors


def cmd_costruisci(rep):
    print(f"=== COSTRUISCI {rep} ===")
    raw, text, ann = load_pkg(rep)
    if not check_pkg(rep, raw, text, ann):
        die("il pacchetto non e' coerente: fermati e avvisa lo studente")
    errors = []

    # --- decisioni
    dec_rows, e = read_jsonl(WORK / f"{rep}_decisioni.jsonl", ["id", "decision"])
    errors += e
    dec_rows = dec_rows or []
    ids = [m["candidate_id"] for m in ann["mentions"]]
    idset = set(ids)
    dec = {}
    for r in dec_rows:
        cid, d = r["id"], str(r["decision"]).strip().upper()
        if cid not in idset:
            errors.append(f"decisione per un ID che non esiste: {cid}")
        elif cid in dec and dec[cid]["decision"] != d:
            errors.append(f"{cid}: due decisioni diverse ({dec[cid]['decision']} e {d})")
        elif d not in VALID:
            errors.append(f"{cid}: decisione non valida {r['decision']!r}")
        else:
            r = dict(r)
            r["decision"] = d
            dec[cid] = r
    missing = [c for c in ids if c not in dec]
    if missing:
        errors.append(f"mancano le decisioni per {len(missing)} candidati: {', '.join(missing)}")

    # --- proposte
    props_out = []
    prop_path = WORK / f"{rep}_proposte.jsonl"
    prop_rows = []
    if prop_path.exists():
        prop_rows, e = read_jsonl(prop_path, ["surface"])
        errors += e
        prop_rows = prop_rows or []
    else:
        print(f"  nessun file {prop_path.name}: nessuna mention proposta")
    spans = {(m["start_char"], m["end_char_exclusive"]) for m in ann["mentions"]}
    seen = set()
    for i, p in enumerate(prop_rows, start=1):
        surf = p["surface"]
        before = p.get("prima", "") or ""
        label = p.get("pid", f"riga {i}")
        if not surf:
            errors.append(f"proposta {label}: surface vuota")
            continue
        needle = before + surf
        hits, start = [], 0
        while True:
            k = text.find(needle, start)
            if k < 0:
                break
            hits.append(k + len(before))
            start = k + 1
        if len(hits) == 0:
            errors.append(f"proposta {label} {surf!r}: testo non trovato nel report "
                          f"(controlla che 'prima' e 'surface' siano copiati esattamente)")
            continue
        if len(hits) > 1:
            errors.append(f"proposta {label} {surf!r}: trovata {len(hits)} volte, serve un 'prima' piu' lungo "
                          f"per indicare quale occorrenza")
            continue
        s = hits[0]
        e_ = s + len(surf)
        if (s, e_) in spans:
            errors.append(f"proposta {label} {surf!r}: coincide con un candidato gia' esistente, va tolta")
            continue
        if (s, e_) in seen:
            errors.append(f"proposta {label} {surf!r}: duplicata")
            continue
        seen.add((s, e_))
        props_out.append({"start_char": s, "end_char_exclusive": e_, "surface": surf,
                          "notes": str(p.get("why", "")).strip(), "_src": label})

    if errors:
        print("  Problemi da risolvere prima di poter costruire il file:")
        for x in errors:
            print(f"  ERRORE: {x}")
        print("RISULTATO: NON COSTRUITO - usa il prompt F2 della guida con questi errori")
        sys.exit(1)

    # --- scrittura
    new = json.loads(json.dumps(ann))
    for m in new["mentions"]:
        r = dec[m["candidate_id"]]
        m["decision"] = r["decision"]
        doubtful = str(r.get("doubt", "")).strip().lower() in ("true", "yes", "si", "sì", "1")
        m["notes"] = str(r.get("note", "")).strip() if doubtful else m.get("notes", "")
    props_out.sort(key=lambda x: x["start_char"])
    new["new_mention_proposals"] = [
        {"proposal_local_id": f"N{i:03d}", "start_char": p["start_char"],
         "end_char_exclusive": p["end_char_exclusive"], "surface": p["surface"], "notes": p["notes"]}
        for i, p in enumerate(props_out, start=1)]
    new["entity_review_complete"] = True
    new["relation_review_complete"] = False
    new["report_complete"] = False

    OUT.mkdir(exist_ok=True)
    LOG.mkdir(exist_ok=True)
    out_json = OUT / f"{rep}_annotation.json"
    out_json.write_text(json.dumps(new, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    out_csv = LOG / f"{rep}_rationale.csv"
    with open(out_csv, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["tipo", "id", "start_char", "end_char_exclusive", "surface", "decision",
                    "rule", "doubt", "note_en", "rationale"])
        for m in ann["mentions"]:
            r = dec[m["candidate_id"]]
            w.writerow(["candidate", m["candidate_id"], m["start_char"], m["end_char_exclusive"], m["surface"],
                        r["decision"], r.get("rule", ""), r.get("doubt", ""), r.get("note", ""), r.get("why", "")])
        for i, p in enumerate(props_out, start=1):
            w.writerow(["proposal", f"N{i:03d}", p["start_char"], p["end_char_exclusive"], p["surface"],
                        "", "", "", "", p["notes"]])

    cnt = {"PRESENT": 0, "ABSENT": 0}
    for m in new["mentions"]:
        cnt[m["decision"]] += 1
    nnotes = sum(1 for m in new["mentions"] if m.get("notes"))
    print(f"  scritto {out_json}")
    print(f"  scritto {out_csv}")
    print(f"  PRESENT: {cnt['PRESENT']}  ABSENT: {cnt['ABSENT']}  dubbi con nota: {nnotes}  proposte: {len(props_out)}")

    # --- validazione finale con lo stesso codice di validate_annotatoreA.py
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import validate_annotatoreA as v
        ok = v.validate_e1(str(INP / f"{rep}_annotation.json"), str(INP / f"{rep}.txt"), str(out_json))
        sys.exit(0 if ok else 1)
    except ImportError:
        print("  (validate_annotatoreA.py non trovato nella stessa cartella: lancia la validazione a mano)")


def main():
    try:
        sys.stdout.reconfigure(errors="replace")
    except AttributeError:
        pass
    if len(sys.argv) != 3 or sys.argv[1] not in ("prepara", "costruisci"):
        print(__doc__)
        sys.exit(1)
    rep = sys.argv[2].upper()
    if sys.argv[1] == "prepara":
        cmd_prepara(rep)
    else:
        cmd_costruisci(rep)


if __name__ == "__main__":
    main()
