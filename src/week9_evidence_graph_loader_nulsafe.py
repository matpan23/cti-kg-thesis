"""Run the frozen Week 3 evidence-graph loader unchanged, reading CSVs written by week5_grounding_r1_nulsafe.py.

That wrapper wrote NUL characters (PDF artefacts) as U+2400 because the csv module of Python 3.10 cannot write
NUL. This wrapper reverses the substitution when the loader reads its CSV inputs, so the exact-slice checks
compare the original text. U+2400 never occurs in the frozen chunks (checked: 0 chunks), so the mapping is
lossless. No other loader logic is touched.
"""
import csv, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import week3_evidence_graph_loader as L  # noqa: E402

def _read_csv(path):
    csv.field_size_limit(1 << 30)
    with open(path, encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            yield {k: (v.replace("␀", "\x00") if isinstance(v, str) else v) for k, v in row.items()}
L.read_csv = _read_csv

if __name__ == "__main__":
    L.main()
