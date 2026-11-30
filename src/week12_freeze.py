"""Week 12 — freeze of the thesis artefacts (run once, on 30 Nov, after the last change to outputs/).

Git stays the registry for everything small. Large artefacts that produce thesis numbers but cannot live in Git
(> 50 MB, or folders ignored since week 2) are packed into .tar.gz archives to attach to a GitHub Release; a manifest
with the SHA-256 of every archived file and of every archive is written to docs/ and committed.

Groups:
  ARCHIVE  untracked files under ARCHIVE_ROOTS + any other untracked file > 50 MB (except EXCLUDE)
  GIT      untracked, not ignored, <= 50 MB, not archived -> release/<tag>/git_add_list.txt (git add --pathspec-from-file)
  EXCLUDE  regenerable or duplicated: Batch request files (rebuilt by week5_extraction_v6_batch.py prepare),
           runner checkpoints (duplicate raw_chunk_extractions.jsonl), previews, backups of chapters
Usage:  python src/week12_freeze.py --dry-run      (plan and sizes only)
        python src/week12_freeze.py                (writes archives, manifest, .gitignore block, git_add_list)
"""
from __future__ import annotations
import argparse, csv, fnmatch, hashlib, json, os, subprocess, tarfile
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TAG = "thesis-freeze-2026-11-30"
REL = ROOT / "release" / TAG
BIG = 50 * 1024 * 1024
ARCHIVE_ROOTS = {
    "week2_chunks_and_v5_2_extraction": ["outputs/week2"],
    "week5_v6_1_full_corpus_extraction": ["outputs/week5/extraction_v6/full"],
    "week6_entity_resolution": ["outputs/week6/v5_2", "outputs/week6/v6_1"],
    "week9_layer3": ["outputs/week9/layer3_v5_2_conservative", "outputs/week9/layer3_v5_2_protocol",
                     "outputs/week9/layer3_v6_1_conservative", "outputs/week9/layer3_v6_1_protocol"],
    "week10_11_embeddings": ["outputs/week10/chunk_embeddings_1024.npy", "outputs/week11/qa/question_embeddings_1024.npy",
                             "outputs/week11/types/definition_embeddings.npz"],
}
EXCLUDE = ["*/checkpoint_results*.jsonl", "outputs/week5/extraction_v6/full/batch/requests_??.jsonl",
           "outputs/_preview*", "outputs/_preview*/*", "*_backup_20??-??-??.tex", "release/*",
           "outputs/week12/second_annotator/*", "outputs/week12/preview/*"]  # blind package keys stay out until the second annotator has returned

def git(*args):
    env = dict(os.environ, GIT_OPTIONAL_LOCKS="0")
    out = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", env=env, check=True).stdout
    return [l.strip().strip('"') for l in out.splitlines() if l.strip()]

def excluded(p): return any(fnmatch.fnmatch(p, g) for g in EXCLUDE)

def sha(p):
    h = hashlib.sha256()
    with open(ROOT / p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
    return h.hexdigest()

def walk(root):
    p = ROOT / root
    if p.is_file(): yield root; return
    for d, _, fs in os.walk(p):
        for f in fs: yield (Path(d) / f).relative_to(ROOT).as_posix()

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--dry-run", action="store_true"); a = ap.parse_args()
    tracked = set(git("ls-files"))
    untracked = [p for p in git("ls-files", "--others", "--exclude-standard") if not excluded(p)]
    plan, seen = defaultdict(list), set()
    for name, roots in ARCHIVE_ROOTS.items():
        for r in roots:
            for p in sorted(walk(r)):
                if p not in tracked and not excluded(p) and p not in seen: plan[name].append(p); seen.add(p)
    for p in untracked:
        if p not in seen and (ROOT / p).stat().st_size > BIG: plan["other_large_files"].append(p); seen.add(p)
    git_add = sorted(p for p in untracked if p not in seen)
    size = lambda ps: sum((ROOT / p).stat().st_size for p in ps)
    print(f"{'archive':40s} {'files':>6s} {'MB':>8s}")
    for n, ps in plan.items(): print(f"{n:40s} {len(ps):6d} {size(ps)/1e6:8.1f}")
    print(f"{'GIT (git add list)':40s} {len(git_add):6d} {size(git_add)/1e6:8.1f}")
    ex = [p for r in [x for v in ARCHIVE_ROOTS.values() for x in v] for p in walk(r) if excluded(p)]
    print(f"{'EXCLUDED (regenerable/duplicates)':40s} {len(ex):6d} {size(ex)/1e6:8.1f}")
    if a.dry_run: return
    REL.mkdir(parents=True, exist_ok=True); rows, arch = [], {}
    for n, ps in plan.items():
        out = REL / f"{n}.tar.gz"
        with tarfile.open(out, "w:gz", compresslevel=6) as t:
            for p in ps:
                t.add(ROOT / p, arcname=p, recursive=False); rows.append({"archive": out.name, "path": p, "bytes": (ROOT / p).stat().st_size, "sha256": sha(p)})
        arch[out.name] = {"files": len(ps), "bytes": out.stat().st_size, "sha256": hashlib.sha256(out.read_bytes()).hexdigest()}
        print("written", out.name, round(out.stat().st_size / 1e6, 1), "MB", flush=True)
    with open(ROOT / "docs/FREEZE_MANIFEST.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["archive", "path", "bytes", "sha256"]); w.writeheader(); w.writerows(rows)
    head = git("rev-parse", "HEAD")[0]
    (ROOT / "docs/FREEZE_SUMMARY.json").write_text(json.dumps({"tag": TAG, "git_head_before_freeze_commit": head,
        "release_assets": arch, "excluded_patterns": EXCLUDE, "how_to_verify": "download the assets, check their sha256 here, "
        "extract at the repository root, then check each file against docs/FREEZE_MANIFEST.csv"}, indent=1), encoding="utf-8")
    (REL / "git_add_list.txt").write_text("\n".join(git_add) + "\n", encoding="utf-8")
    gi = (ROOT / ".gitignore").read_text(encoding="utf-8")
    block = "\n# ==== thesis freeze: artefacts distributed as GitHub Release assets (docs/FREEZE_MANIFEST.csv) ====\nrelease/\n" + \
            "\n".join(EXCLUDE[:4]) + "\n" + "\n".join(p for ps in plan.values() for p in ps) + "\n"
    if "==== thesis freeze" not in gi: (ROOT / ".gitignore").write_text(gi.rstrip() + "\n" + block, encoding="utf-8")
    print("manifest rows", len(rows), "| git add list", len(git_add), "| tag", TAG)

if __name__ == "__main__":
    main()
