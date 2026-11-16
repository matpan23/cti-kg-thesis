"""Week 4b STEP 11I — read-only audit of STEP11H pilot cluster transitions.

Zero LLM/Azure calls, no embedding regeneration, and no canonical-graph writes.
Run from repository root, with inputs under outputs/week4/week4b/week4b-recluster-pilot-v1.
"""
from __future__ import annotations
import argparse
import csv
import collections
import itertools
import json
from pathlib import Path

CONFIGS = (
    "baseline_step11b",
    "baseline_split_0.60",
    "baseline_split_0.70",
    "hdbscan_leaf3_pca24",
    "hdbscan_leaf5_pca32",
)
UNIVERSES = ("entity_relations", "event_arguments")
JUDGEMENTS = ("DIFFERENT", "EQUIVALENT", "INVERSE", "UNCERTAIN")
ASSIGN_COLUMNS = (
    "configuration", "universe", "embedding_request_id", "source_embedding_index",
    "embedding_text", "candidate_group_id", "origin_group_id", "is_noise"
)
SENT_COLUMNS = (
    "configuration", "universe", "candidate_group_id_original", "embedding_request_id",
    "embedding_text", "representative", "judgement", "representative_embedding_request_id",
    "same_candidate_group", "both_grouped", "note"
)
INPUT_DIR = Path("outputs/week4/week4b/week4b-recluster-pilot-v1")
OUTPUT_DIR = Path("outputs/week4/week4b/week4b-cluster-transition-audit-v1")


def read_csv(path: Path, required: tuple[str,...]) -> list[dict[str,str]]:
    if not path.is_file():
        raise ValueError(f"File di input mancante: {path}")
    with path.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        if not reader.fieldnames or any(c not in reader.fieldnames for c in required):
            raise ValueError(f"Colonne mancanti in {path}: {set(required) - set(reader.fieldnames or [])}")
        return list(reader)


def load_and_validate(input_dir: Path, strict: bool=True):
    assignments = read_csv(input_dir/"pilot_assignments_by_configuration.csv", ASSIGN_COLUMNS)
    sentinels = read_csv(input_dir/"sentinel_pair_audit.csv", SENT_COLUMNS)
    index: dict[tuple[str,str,str],dict[str,str]] = {}
    base_by_key: dict[tuple[str,str],dict[str,str]] = {}
    counts = collections.Counter()
    for row in assignments:
        cfg, univ, rid = (row[c] for c in ("configuration", "universe", "embedding_request_id"))
        if cfg not in CONFIGS or univ not in UNIVERSES or not rid:
            raise ValueError(f"Configurazione/universo/id imprevisti nelle assegnazioni: {row}")
        key = (cfg,univ,rid)
        if key in index:
            raise ValueError(f"Duplicato nelle assegnazioni: {key}")
        if row["is_noise"] not in ("YES","NO"):
            raise ValueError(f"is_noise non valido: {key}")
        if (row["is_noise"] == "YES") != (not row["candidate_group_id"]):
            raise ValueError(f"Incoerenza noise/group: {key}")
        index[key] = row
        counts[(cfg,univ)] += 1
        if cfg=="baseline_step11b":base_by_key[(univ,rid)]=row
    if strict and (len(assignments)!=8000 or any(counts[(c,u)] != 800 for c in CONFIGS for u in UNIVERSES)):
        raise ValueError(f"Attese 8000 assegnazioni, 800 per config/universe: {dict(counts)}")
    for row in assignments:
        cfg,univ,rid=row["configuration"],row["universe"],row["embedding_request_id"]
        origin = base_by_key.get((univ,rid))
        if not origin:
            raise ValueError(f"ID assente nella baseline: {univ}/{rid}")
        for field in ("embedding_text","source_embedding_index"):
            if row[field]!=origin[field]:
                raise ValueError(f"Identità embedding alterata: {cfg}/{univ}/{rid} / {field}")
        if row["origin_group_id"]!=origin["candidate_group_id"]:
            raise ValueError(f"Provenienza baseline incoerente: {cfg}/{univ}/{rid}")
    sentinel_keys: set[tuple[str,str,str]] = set()
    sentinel_counts = collections.Counter()
    sentinel_base = {}
    for row in sentinels:
        cfg,univ,rid=row["configuration"],row["universe"],row["embedding_request_id"]
        if cfg not in CONFIGS or univ not in UNIVERSES or row["judgement"] not in JUDGEMENTS:
            raise ValueError(f"Sentinella con configurazione/universo/giudizio imprevisto: {row}")
        key=(cfg,univ,rid)
        if key in sentinel_keys:
            raise ValueError(f"Sentinella duplicata: {key}")
        sentinel_keys.add(key)
        sentinel_counts[cfg]+=1
        member = index.get(key)
        rep = index.get((cfg,univ,row["representative_embedding_request_id"]))
        if member is None or rep is None:
            raise ValueError(f"Sentinella non collegabile alle assegnazioni: {key}")
        if row["embedding_text"]!=member["embedding_text"]:
            raise ValueError(f"Testo sentinella alterato: {key}")
        if row["candidate_group_id_original"] != member["origin_group_id"]:
            raise ValueError(f"Gruppo baseline sentinella alterato: {key}")
        if row["representative"] != rep["embedding_text"]:
            raise ValueError(f"Rappresentante non corrispondente: {key}")
        same = member["is_noise"]=="NO" and rep["is_noise"]=="NO" and member["candidate_group_id"]==rep["candidate_group_id"]
        both = member["is_noise"]=="NO" and rep["is_noise"]=="NO"
        if row["same_candidate_group"]!=("YES" if same else "NO") or row["both_grouped"]!=("YES" if both else "NO"):
            raise ValueError(f"Sentinel flags incoerenti con assegnazioni: {key}")
        content=(univ,rid,row["representative_embedding_request_id"],row["judgement"])
        if cfg=="baseline_step11b":sentinel_base[(univ,rid)]=content
        elif strict and sentinel_base.get((univ,rid))!=content:
            raise ValueError(f"Giudizio modificato fra configurazioni: {key}")
    if strict and (len(sentinels)!=1230 or any(sentinel_counts[c]!=246 for c in CONFIGS)):
        raise ValueError(f"Attese 1230 sentinelle (246 per configurazione): {dict(sentinel_counts)}")
    return assignments,sentinels,index


def outcome(member:dict[str,str],rep:dict[str,str]) -> str:
    if member["is_noise"]=="NO" and rep["is_noise"]=="NO":
        return "SAME_GROUP" if member["candidate_group_id"]==rep["candidate_group_id"] else "DIFFERENT_GROUPS"
    if member["is_noise"]=="YES" and rep["is_noise"]=="YES":
        return "BOTH_NOISE"
    return "MEMBER_NOISE" if member["is_noise"]=="YES" else "REPRESENTATIVE_NOISE"


def count_pair_categories(groups:dict[str,list[dict[str,str]]]):
    totals=collections.Counter(); novel=[]
    for gid,rows in sorted(groups.items()):
        for x,y in itertools.combinations(rows,2):
            a,b=x["origin_group_id"],y["origin_group_id"]
            if a and a==b: category="BASELINE_SAME_GROUP"
            elif a and b: category="BASELINE_DIFFERENT_GROUPS"
            elif a or b: category="BASELINE_GROUP_AND_NOISE"
            else: category="BASELINE_BOTH_NOISE"
            totals[category]+=1
            if category!="BASELINE_SAME_GROUP":
                novel.append({
                    "universe":x["universe"],"new_group_id":gid,"category":category,
                    "member_a_id":x["embedding_request_id"],"member_a_text":x["embedding_text"],
                    "member_a_baseline_group":a,"member_b_id":y["embedding_request_id"],
                    "member_b_text":y["embedding_text"],"member_b_baseline_group":b,
                    "review_decision":"","review_notes":""
                })
    return totals,novel


def make_report(assignments,sentinels,index):
    sa=collections.Counter()
    outcome_rows=[]
    for r in sentinels:
        key=(r["configuration"],r["universe"],r["embedding_request_id"])
        rep=index[(r["configuration"],r["universe"],r["representative_embedding_request_id"])]
        o=outcome(index[key],rep)
        sa[(r["configuration"],r["universe"],r["judgement"],o)]+=1
    for cfg in CONFIGS:
        for u in UNIVERSES:
            for j in JUDGEMENTS:
                for o in ("SAME_GROUP","DIFFERENT_GROUPS","MEMBER_NOISE","REPRESENTATIVE_NOISE","BOTH_NOISE"):
                    n=sa[(cfg,u,j,o)]
                    if n:outcome_rows.append({"configuration":cfg,"universe":u,"judgement":j,"outcome":o,"count":n})
    transition_rows=[]; novel_leaf3=[]
    for cfg in CONFIGS:
        for u in UNIVERSES:
            rows=[r for r in assignments if r["configuration"]==cfg and r["universe"]==u]
            migration=collections.Counter()
            groups=collections.defaultdict(list)
            for r in rows:
                migration[("GROUPED" if r["origin_group_id"] else "NOISE", "GROUPED" if r["is_noise"]=="NO" else "NOISE")]+=1
                if r["is_noise"]=="NO":groups[r["candidate_group_id"]].append(r)
            pairs,novel=count_pair_categories(groups)
            if cfg=="hdbscan_leaf3_pca24":novel_leaf3.extend(novel)
            transition_rows.append({
                "configuration":cfg,"universe":u,"groups":len(groups),
                "assigned":sum(len(g) for g in groups.values()),"noise":sum(r["is_noise"]=="YES" for r in rows),
                "singletons":sum(len(g)==1 for g in groups.values()),
                "baseline_grouped_still_grouped":migration[("GROUPED","GROUPED")],
                "baseline_grouped_to_noise":migration[("GROUPED","NOISE")],
                "baseline_noise_to_grouped":migration[("NOISE","GROUPED")],
                "baseline_noise_still_noise":migration[("NOISE","NOISE")],
                "pairs_baseline_same":pairs["BASELINE_SAME_GROUP"],
                "pairs_new_cross_baseline_groups":pairs["BASELINE_DIFFERENT_GROUPS"],
                "pairs_new_group_noise":pairs["BASELINE_GROUP_AND_NOISE"],
                "pairs_new_both_noise":pairs["BASELINE_BOTH_NOISE"],
                "all_pairs":sum(pairs.values())
            })
    rank={"BASELINE_DIFFERENT_GROUPS":0,"BASELINE_GROUP_AND_NOISE":1,"BASELINE_BOTH_NOISE":2}
    novel_leaf3.sort(key=lambda r:(rank[r["category"]],r["universe"],r["new_group_id"],r["member_a_id"],r["member_b_id"]))
    def score(cfg,j,cat):
        return sum(v for (c,u,ju,o),v in sa.items() if c==cfg and ju==j and (o==cat or cat=="NOISE" and o.endswith("NOISE")))
    out=[]
    out.append("# Week 4b — STEP 11I: audit delle transizioni di cluster")
    out.append("")
    out.append("**Analisi offline, diagnostica e non supervisionata.** I giudizi LLM predicate-only non sono un Gold Standard; nessun nuovo embedding, Azure o merge.")
    out.append("")
    out.append("## Cosa succede alle 229 sentinelle DIFFERENT")
    out.append("")
    out.append("| Configurazione | Insieme | Gruppi distinti | Almeno un rumore |")
    out.append("|---|---:|---:|---:|")
    for cfg in CONFIGS:
        out.append(f"| {cfg} | {score(cfg,'DIFFERENT','SAME_GROUP')} | {score(cfg,'DIFFERENT','DIFFERENT_GROUPS')} | {score(cfg,'DIFFERENT','NOISE')} |")
    out.append("")
    out.append("**Attenzione:** un giudizio DIFFERENT non più co-raggruppato perché un predicato è rumore non è prova di corretta separazione.")
    out.append("")
    out.append("## Equivalenze LLM non identiche (12; da verificare)")
    out.append("")
    out.append("| Configurazione | Insieme | Gruppi distinti | Almeno un rumore |")
    out.append("|---|---:|---:|---:|")
    for cfg in CONFIGS:
        out.append(f"| {cfg} | {score(cfg,'EQUIVALENT','SAME_GROUP')} | {score(cfg,'EQUIVALENT','DIFFERENT_GROUPS')} | {score(cfg,'EQUIVALENT','NOISE')} |")
    out.append("")
    out.append("## Transizioni e coppie nuove")
    out.append("")
    out.append("| Configurazione | Universo | Raggruppati | Noise | Ex-noise recuperati | Raggruppati persi | Coppie baseline mantenute | Coppie nuove |")
    out.append("|---|---|---:|---:|---:|---:|---:|---:|")
    for r in transition_rows:
        new = int(r['pairs_new_cross_baseline_groups'])+int(r['pairs_new_group_noise'])+int(r['pairs_new_both_noise'])
        out.append(f"| {r['configuration']} | {r['universe']} | {r['assigned']} | {r['noise']} | {r['baseline_noise_to_grouped']} | {r['baseline_grouped_to_noise']} | {r['pairs_baseline_same']} | {new} |")
    out.append("")
    out.append("### Dettaglio leaf3/pca24 (1.600 predicati campionati)")
    out.append("")
    leaf3=[r for r in transition_rows if r["configuration"]=="hdbscan_leaf3_pca24"]
    def total(field):return sum(int(r[field]) for r in leaf3)
    out.append(f"- Originalmente raggruppati ancora assegnati: **{total('baseline_grouped_still_grouped')}**; originali raggruppati divenuti rumore: **{total('baseline_grouped_to_noise')}**.")
    out.append(f"- Ex-rumore ora assegnati a un gruppo: **{total('baseline_noise_to_grouped')}**; ex-rumore ancora nel rumore: **{total('baseline_noise_still_noise')}**.")
    out.append(f"- Coppie conservate dalla baseline: **{total('pairs_baseline_same')}**; nuove coppie: **{total('pairs_new_cross_baseline_groups')+total('pairs_new_group_noise')+total('pairs_new_both_noise')}**.")
    out.append(f"- Nuove coppie fra precedenti cluster differenti: **{total('pairs_new_cross_baseline_groups')}**; vecchio cluster + ex-rumore: **{total('pairs_new_group_noise')}**; due ex-rumore: **{total('pairs_new_both_noise')}**.")
    out.append("")
    out.append("Per leaf3 le coppie nuove comprendono tutte le coppie mai co-raggruppate nella baseline: ex-rumore/ex-rumore, ex-rumore/cluster, oppure fra cluster diversi. **Non** sono automaticamente vere equivalenze.")
    out.append("")
    out.append("## Decisione metodologica")
    out.append("")
    out.append("- Non approvare leaf3/pca24 solo dal calo delle sentinelle co-raggruppate; confrontare veri split contro astensioni e coppie nuove.")
    out.append("- Esaminare prioritariamente in `novel_pairs_leaf3.csv` le 11 coppie `BASELINE_DIFFERENT_GROUPS`, seguite da un campione stratificato delle 525 `BASELINE_GROUP_AND_NOISE` e 233 `BASELINE_BOTH_NOISE`.")
    out.append("- Non utilizzare i giudizi LLM per calcolare accuracy, precision, F1 o compression ratio finale.")
    out.append("- La fase successiva consigliata è definire semanticamente e verificare gruppi candidati in stile Extract → Define → Canonicalize; prima del KG canonico va ripristinato il legame con le evidence span sorgenti (Cancello 2).")
    out.append("- Conservare inalterati Layer 1, Gold Standard Week 4a e tutti gli output di esperimento precedenti.")
    out.append("")
    out.append("## Tracciabilità")
    out.append("")
    out.append("- Input: STEP 11H, due CSV originali. Cross-check completo ID, testo, indici, gruppo di origine e flags di rumore.")
    out.append("- Metodo: conteggio esaustivo di tutte le coppie co-raggruppate, separate per provenienza dalla baseline; nessun campionamento casuale in questo audit.")
    out.append(f"- Coppie nuove leaf3 esportate: {len(novel_leaf3)}.")
    return '\n'.join(out)+'\n', outcome_rows, transition_rows, novel_leaf3


def export_csv(path:Path,rows:list[dict[str,object]]) -> None:
    if not rows:raise ValueError(f"Nessuna riga da esportare: {path}")
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]))
        writer.writeheader();writer.writerows(rows)


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    task=parser.add_mutually_exclusive_group(required=True)
    task.add_argument('--check-only',action='store_true')
    task.add_argument('--audit',action='store_true')
    parser.add_argument('--input-dir',type=Path,default=INPUT_DIR)
    parser.add_argument('--output-dir',type=Path,default=OUTPUT_DIR)
    args=parser.parse_args(argv)
    assignments,sentinels,index=load_and_validate(args.input_dir)
    print(f"INPUT PASS: {len(assignments)} assegnazioni, {len(sentinels)} sentinelle; 5 configurazioni × 2 universi")
    report,outcomes,transitions,novel=make_report(assignments,sentinels,index)
    print(f"AUDIT PASS: leaf3 nuove coppie={len(novel)} | gruppi baseline distinti={sum(r['category']=='BASELINE_DIFFERENT_GROUPS' for r in novel)}")
    if args.check_only:
        print("CHECK-ONLY PASS: zero file scritti, zero Azure, zero merge.")
        return
    args.output_dir.mkdir(parents=True,exist_ok=True)
    (args.output_dir/'step11i_results.md').write_text(report,encoding='utf-8')
    export_csv(args.output_dir/'sentinel_outcome_breakdown.csv',outcomes)
    export_csv(args.output_dir/'cluster_transition_summary.csv',transitions)
    export_csv(args.output_dir/'novel_pairs_leaf3.csv',novel)
    print(f"EXPORT PASS: {args.output_dir}")
    print("STOP: non scegliere automaticamente il clustering e non eseguire --full.")

if __name__=='__main__':main()
