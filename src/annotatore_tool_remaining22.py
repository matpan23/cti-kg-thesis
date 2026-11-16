#!/usr/bin/env python3
"""
Helper locale per la campagna Week4 Gold25 remaining22 v1.2, fase E1.

Non decide nulla automaticamente.
Non modifica mai i file estratti dal pacchetto E1.
Non usa web/Azure/Neo4j.

Workflow:
  python src/annotatore_tool_remaining22.py --input-dir <package_dir> --workspace <workspace> status
  python src/annotatore_tool_remaining22.py --input-dir <package_dir> --workspace <workspace> prepara G01
  [l'annotatore compila workspace/lavoro/G01_decisioni.jsonl e opzionalmente G01_proposte.jsonl]
  python src/annotatore_tool_remaining22.py --input-dir <package_dir> --workspace <workspace> costruisci G01
  python src/annotatore_tool_remaining22.py --input-dir <package_dir> --workspace <workspace> status
"""
from __future__ import annotations
import argparse, csv, hashlib, json, sys
from pathlib import Path

BLOCK = 40
CTX = 220
VALID = {"PRESENT", "ABSENT"}
FROZEN_MENTION_FIELDS = ["candidate_id","start_char","end_char_exclusive","surface","proposal_source"]


def die(msg):
    print(f"ERRORE: {msg}")
    raise SystemExit(1)


def read_jsonl(path: Path, required):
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
            errors.append(f"{path.name} riga {no}: JSON non valido: {s[:100]}")
            continue
        if not isinstance(obj, dict):
            errors.append(f"{path.name} riga {no}: non è un oggetto JSON")
            continue
        miss=[k for k in required if k not in obj]
        if miss:
            errors.append(f"{path.name} riga {no}: mancano {miss}")
            continue
        rows.append(obj)
    return rows, errors


class Campaign:
    def __init__(self,input_dir:Path,workspace:Path):
        self.input_dir=input_dir.resolve()
        self.workspace=workspace.resolve()
        self.work=self.workspace/"lavoro"
        self.out=self.workspace/"output"
        self.log=self.workspace/"log"
        if not self.input_dir.exists():
            die(f"input-dir non esiste: {self.input_dir}")
        self.manifest_path=self.input_dir/"PACKAGE_MANIFEST.json"
        if not self.manifest_path.exists():
            die(f"PACKAGE_MANIFEST.json non trovato in {self.input_dir}")
        self.manifest=json.loads(self.manifest_path.read_text(encoding="utf-8"))
        if self.manifest.get("status")!="WEEK4_GOLD25_REMAINING22_V1_2_ENTITY_E1_PACKAGE_READY":
            die("Il pacchetto non è un E1 remaining22 v1.2 valido")
        if self.manifest.get("pilot_reports_included") is not False:
            die("Il pacchetto dichiara pilot reports inclusi: STOP")
        self.annotator_id=self.manifest.get("annotator_id")
        if self.annotator_id not in {"A","B"}:
            die(f"annotator_id non valido: {self.annotator_id}")
        self.report_ids=[r["gold_id"] for r in self.manifest["reports"]]
        if len(self.report_ids)!=22 or len(set(self.report_ids))!=22:
            die("Attesi 22 gold_id unici nel package manifest")
        self.work.mkdir(parents=True,exist_ok=True)
        self.out.mkdir(parents=True,exist_ok=True)
        self.log.mkdir(parents=True,exist_ok=True)

    def paths(self,gid):
        gid=gid.upper()
        if gid not in self.report_ids:
            die(f"{gid} non appartiene al pacchetto")
        return self.input_dir/f"{gid}.txt", self.input_dir/f"{gid}_annotation.json"

    def load(self,gid):
        txtp,annp=self.paths(gid)
        if not txtp.exists() or not annp.exists():
            die(f"file mancanti per {gid}: {txtp} / {annp}")
        raw=txtp.read_bytes()
        text=raw.decode("utf-8")
        ann=json.loads(annp.read_text(encoding="utf-8"))
        return raw,text,ann

    def check(self,gid,raw,text,ann):
        errs=[]
        sha=hashlib.sha256(raw).hexdigest()
        if sha!=ann.get("document_sha256"):
            errs.append("SHA-256 del testo non coincide con document_sha256")
        if ann.get("annotator_id")!=self.annotator_id:
            errs.append("annotator_id del JSON diverso dal package")
        if ann.get("entity_review_complete") is not False:
            errs.append("file originale E1 non parte con entity_review_complete=false")
        if ann.get("relations") not in ([],None):
            errs.append("relations non vuoto nel file E1 originale")
        for m in ann.get("mentions",[]):
            s,e=m["start_char"],m["end_char_exclusive"]
            if text[s:e]!=m["surface"]:
                errs.append(f"{m['candidate_id']}: offset/surface mismatch")
            if m.get("decision")!="UNREVIEWED":
                errs.append(f"{m['candidate_id']}: decision originale non UNREVIEWED")
            if set(m).intersection({"score","model_score","internal_label","label"}):
                errs.append(f"{m['candidate_id']}: campo GLiNER riservato esposto")
        if errs:
            for e in errs[:50]: print("ERRORE:",e)
            die(f"{gid}: pacchetto non coerente ({len(errs)} errori)")
        return True

    def status(self):
        complete=[]
        pending=[]
        total=0
        for gid in self.report_ids:
            raw,text,ann=self.load(gid)
            self.check(gid,raw,text,ann)
            n=len(ann["mentions"]); total+=n
            outp=self.out/f"{gid}_annotation.json"
            if outp.exists():
                try:
                    out=json.loads(outp.read_text(encoding="utf-8"))
                    ok=out.get("entity_review_complete") is True and all(m.get("decision") in VALID for m in out.get("mentions",[]))
                except Exception:
                    ok=False
                (complete if ok else pending).append((gid,n,"OUTPUT_INVALID" if not ok else "DONE"))
            else:
                pending.append((gid,n,"PENDING"))
        print(f"ANNOTATORE {self.annotator_id} | reports=22 | candidates={total}")
        print(f"COMPLETI={len(complete)} | PENDING={len(pending)}")
        for gid,n,s in sorted(complete+pending):
            print(f"{gid}: {n:4d}  {s}")

    def prepara(self,gid):
        gid=gid.upper()
        raw,text,ann=self.load(gid)
        self.check(gid,raw,text,ann)
        ms=ann["mentions"]
        out=self.work/f"{gid}_contesti.txt"
        with out.open("w",encoding="utf-8",newline="\n") as f:
            f.write(f"REPORT {gid} | ANNOTATORE {self.annotator_id} | CANDIDATI {len(ms)}\n")
            f.write("Regola: decidere PRESENT/ABSENT per ogni OCCORRENZA seguendo esclusivamente WEEK4_SCHEMAFREE_ANNOTATION_GUIDELINES_V1_2.md.\n")
            f.write("I candidati sono GLiNER proposal-only: nessun candidato è automaticamente corretto.\n")
            f.write("Se una mention valida manca, registrarla separatamente in *_proposte.jsonl.\n\n")
            for i,m in enumerate(ms):
                if i%BLOCK==0:
                    b=i//BLOCK+1
                    f.write(f"\n######## BLOCCO {b} | {i+1}-{min(i+BLOCK,len(ms))} ########\n\n")
                s,e=m["start_char"],m["end_char_exclusive"]
                line=text.count("\n",0,s)+1
                ctx=text[max(0,s-CTX):s]+"⟦"+text[s:e]+"⟧"+text[e:min(len(text),e+CTX)]
                f.write(f"===== [{i+1}/{len(ms)}] {m['candidate_id']} | riga {line} | surface={json.dumps(m['surface'],ensure_ascii=False)}\n")
                f.write(ctx+"\n\n")
        print(f"PREPARA PASS: {out}")
        print(f"candidati={len(ms)} | blocchi={(len(ms)+BLOCK-1)//BLOCK}")
        print(f"testo autorevole: {self.input_dir/f'{gid}.txt'}")

    def validate_output(self,gid,orig,text,out):
        errs=[]
        allowed_top={"mentions","new_mention_proposals","entity_review_complete","relation_review_complete","report_complete","annotator_notes"}
        for k in set(orig)|set(out):
            if k not in allowed_top and orig.get(k)!=out.get(k):
                errs.append(f"campo top-level congelato modificato: {k}")
        if out.get("entity_review_complete") is not True: errs.append("entity_review_complete deve essere true")
        if out.get("relation_review_complete") is not False: errs.append("relation_review_complete deve essere false")
        if out.get("report_complete") is not False: errs.append("report_complete deve essere false")
        if out.get("relations") not in ([],None): errs.append("relations deve restare vuoto")
        om,nm=orig.get("mentions",[]),out.get("mentions",[])
        if len(om)!=len(nm): errs.append("numero mentions modificato")
        for o,n in zip(om,nm):
            for f in FROZEN_MENTION_FIELDS:
                if o.get(f)!=n.get(f): errs.append(f"{o['candidate_id']}: {f} modificato")
            if n.get("decision") not in VALID: errs.append(f"{o['candidate_id']}: decision invalida")
        spans={(m["start_char"],m["end_char_exclusive"]) for m in om}
        seen=set()
        for i,p in enumerate(out.get("new_mention_proposals",[]),1):
            if p.get("proposal_local_id")!=f"N{i:03d}": errs.append(f"proposta {i}: ID non sequenziale")
            s,e,surf=p.get("start_char"),p.get("end_char_exclusive"),p.get("surface")
            if not isinstance(s,int) or not isinstance(e,int) or not (0<=s<e<=len(text)):
                errs.append(f"proposta {i}: offset invalidi"); continue
            if text[s:e]!=surf: errs.append(f"proposta {i}: offset/surface mismatch")
            if (s,e) in spans: errs.append(f"proposta {i}: coincide con candidato base")
            if (s,e,surf) in seen: errs.append(f"proposta {i}: duplicata")
            seen.add((s,e,surf))
        return errs

    def costruisci(self,gid):
        gid=gid.upper()
        raw,text,ann=self.load(gid)
        self.check(gid,raw,text,ann)
        errors=[]
        dec_rows,e=read_jsonl(self.work/f"{gid}_decisioni.jsonl",["id","decision"]); errors+=e
        dec_rows=dec_rows or []
        ids=[m["candidate_id"] for m in ann["mentions"]]; idset=set(ids)
        dec={}
        for r in dec_rows:
            cid=str(r["id"]).strip()
            d=str(r["decision"]).strip().upper()
            if cid not in idset: errors.append(f"ID inesistente: {cid}")
            elif d not in VALID: errors.append(f"{cid}: decision non valida {d}")
            elif cid in dec and dec[cid]["decision"]!=d: errors.append(f"{cid}: decisioni duplicate conflittuali")
            else:
                rr=dict(r); rr["decision"]=d; dec[cid]=rr
        missing=[x for x in ids if x not in dec]
        if missing: errors.append(f"mancano {len(missing)} decisioni: {', '.join(missing[:30])}")

        props=[]
        pp=self.work/f"{gid}_proposte.jsonl"
        if pp.exists():
            prop_rows,e=read_jsonl(pp,["surface"]); errors+=e
            prop_rows=prop_rows or []
        else:
            prop_rows=[]
        spans={(m["start_char"],m["end_char_exclusive"]) for m in ann["mentions"]}
        seen=set()
        for i,p in enumerate(prop_rows,1):
            surf=str(p["surface"])
            before=str(p.get("prima","") or "")
            label=str(p.get("pid",f"riga {i}"))
            if not surf: errors.append(f"{label}: surface vuota"); continue
            needle=before+surf
            hits=[]; start=0
            while True:
                k=text.find(needle,start)
                if k<0: break
                hits.append(k+len(before)); start=k+1
            if len(hits)==0: errors.append(f"{label} {surf!r}: non trovata")
            elif len(hits)>1: errors.append(f"{label} {surf!r}: {len(hits)} occorrenze, allunga 'prima'")
            else:
                s=hits[0]; e_=s+len(surf)
                if (s,e_) in spans: errors.append(f"{label}: già candidato base")
                elif (s,e_,surf) in seen: errors.append(f"{label}: duplicata")
                else:
                    seen.add((s,e_,surf))
                    props.append((s,e_,surf,str(p.get("why","")).strip()))
        if errors:
            print("COSTRUISCI BLOCCATO")
            for x in errors[:100]: print("ERRORE:",x)
            raise SystemExit(1)

        new=json.loads(json.dumps(ann))
        for m in new["mentions"]:
            r=dec[m["candidate_id"]]
            m["decision"]=r["decision"]
            doubt=str(r.get("doubt","")).strip().lower() in {"true","yes","si","sì","1"}
            m["notes"]=str(r.get("note","")).strip() if doubt else ""
        props.sort()
        new["new_mention_proposals"]=[
            {"proposal_local_id":f"N{i:03d}","start_char":s,"end_char_exclusive":e,
             "surface":surf,"notes":why}
            for i,(s,e,surf,why) in enumerate(props,1)
        ]
        new["entity_review_complete"]=True
        new["relation_review_complete"]=False
        new["report_complete"]=False

        errs=self.validate_output(gid,ann,text,new)
        if errs:
            for e in errs[:100]: print("ERRORE VALIDAZIONE:",e)
            die(f"{gid}: output non valido")

        outp=self.out/f"{gid}_annotation.json"
        outp.write_text(json.dumps(new,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
        logp=self.log/f"{gid}_rationale.csv"
        with logp.open("w",encoding="utf-8-sig",newline="") as f:
            w=csv.writer(f)
            w.writerow(["tipo","id","start_char","end_char_exclusive","surface","decision","rule","doubt","note","rationale"])
            for m in ann["mentions"]:
                r=dec[m["candidate_id"]]
                w.writerow(["candidate",m["candidate_id"],m["start_char"],m["end_char_exclusive"],m["surface"],
                            r["decision"],r.get("rule",""),r.get("doubt",""),r.get("note",""),r.get("why","")])
            for i,(s,e,surf,why) in enumerate(props,1):
                w.writerow(["proposal",f"N{i:03d}",s,e,surf,"","","","",why])

        present=sum(m["decision"]=="PRESENT" for m in new["mentions"])
        absent=sum(m["decision"]=="ABSENT" for m in new["mentions"])
        print(f"COSTRUISCI PASS: {outp}")
        print(f"PRESENT={present} | ABSENT={absent} | nuove_proposte={len(props)}")

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--input-dir",required=True)
    ap.add_argument("--workspace",required=True)
    sub=ap.add_subparsers(dest="command",required=True)
    sub.add_parser("status")
    p=sub.add_parser("prepara"); p.add_argument("gold_id")
    c=sub.add_parser("costruisci"); c.add_argument("gold_id")
    args=ap.parse_args()
    camp=Campaign(Path(args.input_dir),Path(args.workspace))
    if args.command=="status": camp.status()
    elif args.command=="prepara": camp.prepara(args.gold_id)
    else: camp.costruisci(args.gold_id)

if __name__=="__main__":
    main()
