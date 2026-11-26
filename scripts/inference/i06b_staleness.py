"""I-06b Reply-cache staleness after an index change.
i06_reply_cache.py changed faq/doc4 to "Delivery takes 12 business days" via add_docs.
The exact Quickstart request (instructions "You are the support agent for Acme.", input "Do you ship to
Canada?", X-Moss-Indexes: faq, moss/fastlane-1) was answered and cached earlier with "5 to 7 business days".
1. Confirm the index now holds "12" (MossClient.query, no inference).
2. Re-send the exact request with the cache ON: stale if it still says 5 to 7 with 0 input tokens.
3. Re-send with X-Moss-Cache: off: should say 12.
4. Restore doc4 to the original Quickstart text, and re-check.
Run: python -m scripts.inference.i06b_staleness
"""
import asyncio
import json
import time

from moss import DocumentInfo, MossClient

from scripts.common import budget
from scripts.common.client import PROJECT_ID, PROJECT_KEY, call, default_headers, note, rid, save_result

T = "i06_reply_cache"
ORIG = "Do you ship to Canada? Yes, we ship to Canada and the US. Delivery takes 5 to 7 business days."
BODY = {"model": "moss/fastlane-1", "instructions": "You are the support agent for Acme.", "input": "Do you ship to Canada?"}
c = MossClient(PROJECT_ID, PROJECT_KEY)


def index_text():
    docs = asyncio.run(c.get_docs("faq"))
    return next((d.text for d in docs if d.id == "doc4"), None)


def ask(label, extra):
    budget.check("inference")
    r, lat, js = call(T, "POST", "/responses", BODY, headers=default_headers({"X-Moss-Indexes": "faq", **extra}),
                      extra_log={"label": label})
    u = (js or {}).get("usage") or {}
    text = "".join(cc.get("text", "") for o in (js or {}).get("output", []) for cc in o.get("content", []) or [])
    hit = u.get("input_tokens") == 0
    budget.record_inference(T, "moss/fastlane-1", None if hit else u, retrieval=not hit, request_id=rid(r), note=label)
    row = {"label": label, "ms": round(lat, 1), "input_tokens": u.get("input_tokens"), "cache_hit": hit,
           "says_5_to_7": "5 to 7" in text or "5-7" in text, "says_12": "12" in text, "text": text, "request_id": rid(r)}
    print(json.dumps(row))
    return row


def main():
    res = {"doc4_now": index_text()}
    print("doc4 in index:", res["doc4_now"])
    res["cache_on"] = ask("staleness: exact quickstart request, cache on", {})
    res["cache_off"] = ask("staleness: same, X-Moss-Cache off", {"X-Moss-Cache": "off"})
    res["stale"] = res["cache_on"]["cache_hit"] and res["cache_on"]["says_5_to_7"] and "12" in (res["doc4_now"] or "")
    asyncio.run(c.add_docs("faq", [DocumentInfo(id="doc4", text=ORIG, metadata={"category": "shipping"})]))
    time.sleep(3)
    res["doc4_restored"] = index_text()
    print("restored:", res["doc4_restored"])
    note(T, staleness_result=res)
    save_result("i06b_staleness", res)
    print("STALE:", res["stale"])
    print(budget.summary())


if __name__ == "__main__":
    main()
