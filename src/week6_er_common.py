"""Weeks 6–8 — shared helpers for entity resolution (stdlib only)."""
from __future__ import annotations
import csv, re, unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REF = ROOT / "outputs/week1/cross_vendor_expanded_v2"

def nul_safe(f):
    for line in f:
        yield line.replace("\x00", "␀")

def read_csv(p):
    with open(p, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(nul_safe(f)))

def write_csv(p, rows, fields=None):
    p = Path(p); p.parent.mkdir(parents=True, exist_ok=True)
    fields = fields or (list(rows[0].keys()) if rows else ["empty"])
    with open(p, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore", quoting=csv.QUOTE_MINIMAL)
        w.writeheader(); w.writerows(rows)

def norm_surface(s: str) -> str:
    """Spec §2 normalization: NFKC, casefold, whitespace collapsed, outer punctuation stripped."""
    s = unicodedata.normalize("NFKC", s).casefold()
    return " ".join(s.split()).strip(" .,;:()[]{}\"'“”‘’")

def refang(s: str) -> str:
    s = s.replace("[.]", ".").replace("(.)", ".").replace("[dot]", ".").replace("[:]", ":")
    return re.sub(r"^hxxp", "http", s)

IOC_PATTERNS = {
    "HASH": re.compile(r"^(?:[a-f0-9]{32}|[a-f0-9]{40}|[a-f0-9]{64})$"),
    "CVE": re.compile(r"^cve-\d{4}-\d{4,}$"),
    "IPV4": re.compile(r"^\d{1,3}(?:\.\d{1,3}){3}(?::\d+)?$"),
    "URL": re.compile(r"^https?://\S+$"),
    "DOMAIN": re.compile(r"^(?:[a-z0-9-]+\.)+[a-z]{2,}$"),
}

def ioc_kind(n: str):
    """IoC guard key: returns (kind, canonical identifier) or None."""
    r = refang(n.replace(" ", ""))
    for k, pat in IOC_PATTERNS.items():
        if pat.match(r):
            return k, r
    return None
