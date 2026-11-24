"""Run the frozen Grounding R1 unchanged, except that NUL characters (PDF artefacts) in text
fields are written to CSV as U+2400. Needed only on Python < 3.11, whose csv module cannot write
NUL; offsets and all validation logic are untouched."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import week2_revalidate_v5_2_grounding_r1_generic as g  # noqa: E402

_orig = g.write_csv
def _safe(path, rows, fieldnames):
    clean = [{k: (v.replace("\x00", "␀") if isinstance(v, str) else v) for k, v in r.items()} for r in rows]
    return _orig(path, clean, fieldnames)
g.write_csv = _safe

if __name__ == "__main__":
    g.main()
