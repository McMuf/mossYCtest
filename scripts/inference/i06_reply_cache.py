"""I-06 Reply cache.
1. Identical request x3 (cache on): expect 0 prompt tokens + lower latency on repeats.
2. Same request with X-Moss-Cache: off: expect full tokens.
3. Staleness / cache-key checks (a fresh nonce in instructions keeps earlier runs out of the cache):
   a. Ask with X-Moss-Indexes: larkspur-faq (fills the cache with a grounded answer)
   b. Same body, NO index header        -> should not reuse the grounded reply
   c. Same body, index + Retrieve: off  -> should not reuse the grounded reply
   d. Same body, different model        -> should not hit
   e. Change instructions by one word   -> should not hit
4. Real staleness: try add_docs to change an indexed fact, then re-ask (index writes may be blocked).
Run: python -m scripts.inference.i06_reply_cache
"""
import asyncio
import json
import time
import uuid

from scripts.common import budget
from scripts.common.client import PROJECT_ID, PROJECT_KEY, call, default_headers, note, rid, save_result

T = "i06_reply_cache"


def ask(label, body, hdr_extra, model="moss/fastlane-1"):
    budget.check("inference")
    hdr = default_headers(hdr_extra)
    r, lat, js = call(T, "POST", "/responses", dict(body, model=model), headers=hdr, extra_log={"label": label})
    u = (js or {}).get("usage") or {}
    text = "".join(c.get("text", "") for o in (js or {}).get("output", []) for c in o.get("content", []) or [])
    idx = "X-Moss-Indexes" in hdr_extra and hdr_extra.get("X-Moss-Retrieve") != "off"
    hit = u.get("input_tokens") == 0
    budget.record_inference(T, model, None if hit else u, retrieval=idx and not hit, request_id=rid(r), note=label)
    row = {"label": label, "status": r.status_code, "ms": round(lat, 1), "input_tokens": u.get("input_tokens"),
           "output_tokens": u.get("output_tokens"), "cache_hit": hit, "retrieve_ms": r.headers.get("x-moss-retrieve-ms"),
           "request_id": rid(r), "text": text[:200]}
    print(f"{label:40} {r.status_code} {lat:7.1f} ms in={u.get('input_tokens')} out={u.get('output_tokens')} "
          f"hit={hit} | {text[:80]!r}")
    return row


def main():
    rows = []
    nonce = uuid.uuid4().hex[:8]
    base = {"instructions": f"You are the support agent for Larkspur Outfitters. (run {nonce})",
            "input": "How many days do I have to return an item?"}
    for i in range(3):
        rows.append(ask(f"1.identical #{i + 1} (no index)", base, {}))
        time.sleep(0.5)
    rows.append(ask("2.identical, X-Moss-Cache: off", base, {"X-Moss-Cache": "off"}))

    nonce2 = uuid.uuid4().hex[:8]
    b2 = {"instructions": f"You are the support agent for Larkspur Outfitters. (run {nonce2})",
          "input": "How much does express shipping cost?"}
    rows.append(ask("3a.with index (fills cache)", b2, {"X-Moss-Indexes": "larkspur-faq"}))
    rows.append(ask("3a'.with index again (expect hit)", b2, {"X-Moss-Indexes": "larkspur-faq"}))
    rows.append(ask("3b.same body, NO index", b2, {}))
    rows.append(ask("3c.same body, index + Retrieve: off", b2, {"X-Moss-Indexes": "larkspur-faq", "X-Moss-Retrieve": "off"}))
    rows.append(ask("3d.same body, haiku", b2, {"X-Moss-Indexes": "larkspur-faq"}, model="anthropic/claude-haiku-5.5"))
    rows.append(ask("3e.instructions changed by one word", dict(b2, instructions=b2["instructions"].replace("support", "help")),
                    {"X-Moss-Indexes": "larkspur-faq"}))

    # 4. real staleness via add_docs (index writes were blocked earlier by the usage limit)
    stale = {}
    try:
        from moss import DocumentInfo, MossClient
        c = MossClient(PROJECT_ID, PROJECT_KEY)
        asyncio.run(c.add_docs("faq", [DocumentInfo(id="doc4", text="Do you ship to Canada? Yes. Delivery takes 12 business days.")]))
        stale["add_docs"] = "ok"
    except Exception as e:
        stale["add_docs"] = f"blocked: {e!r}"
    note(T, staleness=stale)
    print("add_docs:", stale["add_docs"])

    hits = [r for r in rows if r["label"].startswith("1.")]
    res = {"rows": rows, "staleness": stale,
           "repeat_latency_ms": {"first": hits[0]["ms"], "repeats": [h["ms"] for h in hits[1:]]},
           "verdicts": {
               "repeats_zero_prompt_tokens": all(h["cache_hit"] for h in hits[1:]),
               "cache_off_bypasses": not rows[3]["cache_hit"],
               "no_index_reused_grounded_reply": rows[6]["cache_hit"],
               "retrieve_off_reused_grounded_reply": rows[7]["cache_hit"],
               "other_model_hit": rows[8]["cache_hit"],
               "changed_instructions_hit": rows[9]["cache_hit"]}}
    note(T, result=res["verdicts"])
    save_result(T, res)
    print(json.dumps(res["verdicts"], indent=1))
    print(budget.summary())


if __name__ == "__main__":
    main()
