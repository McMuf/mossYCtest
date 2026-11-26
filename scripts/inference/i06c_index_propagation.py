"""I-06c How long an index update takes to reach grounded inference.
add_docs (async job, docs: "rebuilds the index") changes faq/doc4 to "12 business days". Wait for the
job, then ask the grounded question with X-Moss-Cache: off every 10 s (max 4 min) until the answer
reflects the change. Then restore the original text and time that too, so the index ends as it began.
Run: python -m scripts.inference.i06c_index_propagation
"""
import asyncio
import json
import time

from moss import DocumentInfo, MossClient

from scripts.common import budget
from scripts.common.client import PROJECT_ID, PROJECT_KEY, call, default_headers, note, rid, save_result

T = "i06_reply_cache"
ORIG = "Do you ship to Canada? Yes, we ship to Canada and the US. Delivery takes 5 to 7 business days."
NEW = "Do you ship to Canada? Yes. Delivery takes 12 business days."
BODY = {"model": "moss/fastlane-1", "instructions": "You are the support agent for Acme.",
        "input": "Do you ship to Canada? How long does delivery take?"}
c = MossClient(PROJECT_ID, PROJECT_KEY)


def ask(label):
    budget.check("inference")
    r, lat, js = call(T, "POST", "/responses", BODY,
                      headers=default_headers({"X-Moss-Indexes": "faq", "X-Moss-Cache": "off"}), extra_log={"label": label})
    u = (js or {}).get("usage") or {}
    budget.record_inference(T, "moss/fastlane-1", u, retrieval=True, request_id=rid(r), note=label)
    return "".join(cc.get("text", "") for o in (js or {}).get("output", []) for cc in o.get("content", []) or []), rid(r)


def change(text, want, label):
    t0 = time.time()
    m = asyncio.run(c.add_docs("faq", [DocumentInfo(id="doc4", text=text, metadata={"category": "shipping"})]))
    job_id = getattr(m, "job_id", None) or getattr(m, "jobId", None)
    job_info = {k: str(getattr(m, k)) for k in dir(m) if not k.startswith("_")}
    job_done_s = None
    if job_id:
        try:
            asyncio.run(c.wait_for_job(job_id))
            job_done_s = round(time.time() - t0, 1)
        except Exception as e:
            job_info["wait_error"] = repr(e)
    polls = []
    while time.time() - t0 < 240:
        text_out, req = ask(label)
        polls.append({"t": round(time.time() - t0, 1), "text": text_out[:160], "request_id": req})
        print(label, polls[-1]["t"], "s:", text_out[:100])
        if want in text_out:
            break
        time.sleep(10)
    seen = want in polls[-1]["text"]
    return {"label": label, "mutation_result": job_info, "job_done_s": job_done_s, "propagated": seen,
            "seconds_to_reflect": polls[-1]["t"] if seen else None, "polls": polls}


def main():
    res = {"update": change(NEW, "12", "propagation: update to 12 days")}
    res["restore"] = change(ORIG, "5 to 7", "propagation: restore 5 to 7")
    note(T, propagation=res)
    save_result("i06c_index_propagation", res)
    print(json.dumps({k: {kk: v[kk] for kk in ("job_done_s", "propagated", "seconds_to_reflect")} for k, v in res.items()}))
    print(budget.summary())


if __name__ == "__main__":
    main()
