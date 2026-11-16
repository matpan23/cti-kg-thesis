# Week 2 â€” Semantic recursive chunking V1

## Objective

Transform the finalized 988-report corpus into overlapping text chunks while
preserving absolute character offsets.

This implements Week 2, Activity 1 of the thesis plan:

- recursive splitter;
- semantic boundaries;
- ~1,500 characters per chunk;
- ~200 characters of overlap;
- absolute offsets in the original reconstructed document text.

## Input

Authoritative corpus:

`outputs/week1/expanded_dedup_v2/final_expanded_cleaned_corpus_manifest.csv`

Expected reports:

`988`

## Raw reconstruction

The chunker does not depend on reopening previous text snapshots.

It reconstructs each document from immutable raw sources and verifies the
authoritative text hash:

- Panza: original ZIP member + SHA-256;
- APTnotes: raw PDF + SHA-1;
- CyberMonitor: raw PDF + SHA-1.

PDF text is reconstructed with:

`PyMuPDF==1.28.2`

`page.get_text("text", sort=False)`

and page separator:

`\n\f\n`

The reconstructed text SHA-256 must equal `source_text_sha256` in the final
corpus manifest.

## Chunking policy

Target:

`1500 chars`

Requested overlap:

`200 chars`

Bounds:

`900 <= normal chunk length <= 1800`

The final chunk of a report may be shorter.

Boundary priority:

1. PDF page boundary;
2. paragraph boundary;
3. sentence boundary;
4. line boundary;
5. whitespace;
6. hard character fallback only if no semantic boundary exists in the window.

Each chunk is a contiguous exact substring of the reconstructed document.

Offsets use half-open intervals:

`[start_char, end_char_exclusive)`

so:

```python
chunk_text == document_text[start_char:end_char_exclusive]
```

## Provenance validation

The script checks automatically:

- raw hashes;
- reconstructed document text hash;
- exact chunk slice equality;
- first chunk starts at 0;
- last chunk ends at document length;
- no gaps between consecutive chunks.

For PDF-based reports it also stores absolute page offsets and the first/last
page touched by each chunk.

## Outputs

`outputs/week2/chunking_v1/`

- `chunks.jsonl`
- `chunk_manifest.csv`
- `document_manifest.csv`
- `page_offsets.csv`
- `manual_chunk_review_20.csv`
- `summary.json`
- `document_text/`

## Run

```powershell
pip install -r requirements-week2-chunking.txt
pip freeze > requirements-lock.txt
python src/week2_chunking.py --config configs/week2_chunking.yaml
```

Expected marker:

`WEEK2_CHUNKING_OK`

## Next step

After validating the chunking summary, define the Pydantic Structured Output
schema for schema-free mentions and assertions, then run the first Standard
extraction experiment on 20 reports.

No predefined entity or relation categories may be introduced by the output
schema.
