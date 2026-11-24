#!/usr/bin/env python3
import json, csv
from pathlib import Path

OUT=Path("outputs/week4/week4a/annotations/gold25_remaining22_v1_2/final/L1")
m=json.loads((OUT/"entity_iaa_metrics.json").read_text(encoding="utf-8"))
assert m["n_candidates"]==1689
assert m["n_agreements"]==1507
assert m["n_arbitrated_disagreements"]==182
assert m["gold_present"]==725
assert m["gold_absent"]==964
assert abs(m["pre_arbitration_pooled_cohen_kappa"]-0.780704)<1e-6
assert m["gate_pass"] is True
expected={"G02":67,"G05":180,"G08":86,"G18":127,"G22":265,"G23":0}
for gid,n in expected.items():
    obj=json.loads((OUT/"accepted_mentions"/f"{gid}_gold_present_mentions.json").read_text(encoding="utf-8"))
    assert obj["accepted_mention_count"]==n, (gid,obj["accepted_mention_count"],n)
print("PASS TEST L1 ENTITY FINALIZATION | 1689 candidates | 725 PRESENT | kappa=0.780704")
