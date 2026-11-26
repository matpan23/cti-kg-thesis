"""Week 11 — A4 (eval spec v2.1 §7): frozen v6.1 extraction with an open-weight model (Llama-3.3-70B-Instruct).

Runs the frozen runner week5_schemafree_extraction_v6.py unchanged (checkpoint, localisation, outputs), replacing only
its call_one(): same system prompt v6.1 + the JSON Schema of the same Pydantic model, same user message, temperature 0,
seed 42, JSON mode; output validated with ChunkExtractionOutput; one repair retry quoting the validation error.
Usage (Windows): python src/week11_a4_openweight_runner.py --config configs/week11_a4_llama33_gold25.yaml
"""
from __future__ import annotations
import json, re, sys, time
import week5_schemafree_extraction_v6 as R
from week5_extraction_prompt_v6 import SYSTEM_PROMPT_V6
from week2_extraction_schema_v5_2 import ChunkExtractionOutput
from week5_extraction_v6_batch import user_message

SCHEMA = json.dumps(ChunkExtractionOutput.model_json_schema(), ensure_ascii=False)
SYSTEM = (SYSTEM_PROMPT_V6 + "\n\nOUTPUT FORMAT (mandatory): return ONLY one JSON object, no prose and no code fences, "
          "that validates against this JSON Schema:\n" + SCHEMA)

def _content_to_parsed(text):
    t = (text or "").strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t)
    return ChunkExtractionOutput.model_validate_json(t)

def call_one(chunk, cfg, endpoint, key, deployment, prompt_hash):
    client = R.get_client(endpoint, key, int(cfg["run"]["sdk_max_retries"]))
    units = R.make_units(chunk["text"])
    msgs = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user_message(chunk, units)}]
    t0 = time.perf_counter(); pt = ct = 0; attempts = 0; json_mode = True
    try:
        parsed, last_err = None, None
        while attempts < 2 and parsed is None:
            attempts += 1
            kw = dict(model=deployment, messages=msgs, temperature=float(cfg["generation"]["temperature"]),
                      seed=int(cfg["experiment"]["seed"]), max_tokens=8000)
            try:
                c = client.chat.completions.create(**kw, **({"response_format": {"type": "json_object"}} if json_mode else {}))
            except Exception as exc:
                if json_mode and "response_format" in str(exc):
                    json_mode = False; c = client.chat.completions.create(**kw)
                else:
                    raise
            u = getattr(c, "usage", None); pt += int(getattr(u, "prompt_tokens", 0) or 0); ct += int(getattr(u, "completion_tokens", 0) or 0)
            content = c.choices[0].message.content
            try:
                parsed = _content_to_parsed(content)
            except Exception as exc:
                last_err = f"{type(exc).__name__}: {str(exc)[:800]}"
                msgs = msgs + [{"role": "assistant", "content": (content or "")[:12000]},
                               {"role": "user", "content": "Your previous output did not validate against the JSON Schema: "
                                + last_err + "\nReturn ONLY the corrected JSON object."}]
        if parsed is None:
            raise RuntimeError(f"invalid JSON after {attempts} attempts: {last_err}")
        localized, rejections = R.localize(chunk, parsed)
        raw = {"report_id": chunk["report_id"], "chunk_id": chunk["chunk_id"], "chunk_index": chunk.get("chunk_index"),
               "chunk_start_absolute": chunk["start_char"], "chunk_end_absolute": chunk["end_char_exclusive"],
               "chunk_sha256": chunk.get("chunk_sha256", ""), "prompt_version": cfg["prompt"]["version"] + "+json_schema_in_prompt",
               "prompt_sha256": prompt_hash, "deployment_requested": deployment, "model_returned": getattr(c, "model", ""),
               "seed": int(cfg["experiment"]["seed"]), "temperature": float(cfg["generation"]["temperature"]),
               "latency_seconds": time.perf_counter() - t0, "prompt_tokens": pt, "completion_tokens": ct, "attempts": attempts,
               "json_mode": json_mode, "validation_status": localized["status"], "validation_errors": [r["reason"] for r in rejections],
               "parsed": parsed.model_dump(mode="json")}
        return {"status": localized["status"], "raw": raw, "localized": localized, "rejections": rejections,
                "pt": pt, "ct": ct, "api": attempts, "failure": None}
    except Exception as exc:
        empty = {"entities": [], "events": [], "entity_relations": [], "event_arguments": [],
                 "proposed": {"entities": 0, "events": 0, "entity_relations": 0, "event_arguments": 0}}
        return {"status": "FAILED", "raw": None, "localized": empty, "rejections": [], "pt": pt, "ct": ct, "api": attempts,
                "failure": {"report_id": chunk["report_id"], "chunk_id": chunk["chunk_id"], "failure_type": type(exc).__name__, "details": str(exc)[:2000]}}

R.call_one = call_one

if __name__ == "__main__":
    R.main()
