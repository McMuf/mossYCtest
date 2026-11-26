"""I-08 Model matrix. Compare GET /v1/models with the Models page, then call every listed model once
("Reply with the word OK.", max_output_tokens 256 so reasoning models can finish) on the Moss key.
Also: the deprecated alias `moss`, a made-up id, and a vendor-native name without a key.
Run: python -m scripts.inference.i08_model_matrix
"""
import json
import time

from scripts.common import budget
from scripts.common.client import call, default_headers, note, rid, save_result
from scripts.common.prices import PRICES

T = "i08_model_matrix"
DOC_MODELS = list(PRICES)  # copied from the Models page (docs_snapshot/inference_models.md)
EXTRA = ["moss", "openai/gpt-5-made-up", "gpt-6-luna"]


def main():
    r, _, js = call(T, "GET", "/models")
    listed = [m["id"] for m in js["data"]]
    res = {"models_endpoint": listed, "doc_models": DOC_MODELS,
           "in_docs_not_endpoint": sorted(set(DOC_MODELS) - set(listed)),
           "in_endpoint_not_docs": sorted(set(listed) - set(DOC_MODELS)), "calls": []}
    print("docs vs /models:", len(DOC_MODELS), len(listed), res["in_docs_not_endpoint"], res["in_endpoint_not_docs"])
    for m in DOC_MODELS + EXTRA:
        budget.check("inference")
        r, lat, js = call(T, "POST", "/responses",
                          {"model": m, "input": "Reply with the word OK.", "max_output_tokens": 256},
                          headers=default_headers({"X-Moss-Cache": "off"}), extra_log={"model_tested": m})
        js = js or {}
        u = js.get("usage")
        if r.status_code == 200:
            budget.record_inference(T, m, u, request_id=rid(r))
        text = "".join(c.get("text", "") for o in js.get("output", []) for c in o.get("content", []) or [])
        err = js.get("error") if r.status_code != 200 else None
        row = {"model": m, "http": r.status_code, "code": (err or {}).get("code"), "type": (err or {}).get("type"),
               "message": (err or {}).get("message"), "status": js.get("status"), "model_reported": js.get("model"),
               "text": text[:60], "ms": round(lat, 1), "usage": u, "request_id": rid(r)}
        res["calls"].append(row)
        print(f"{m:36} {r.status_code} {row['code'] or row['status']:22} {lat:7.0f} ms {text[:30]!r} {(row['message'] or '')[:80]}")
        time.sleep(0.3)
    calls = [c for c in res["calls"] if c["model"] in DOC_MODELS]
    res["summary"] = {"doc_models": len(DOC_MODELS),
                      "worked": [c["model"] for c in calls if c["http"] == 200],
                      "model_not_enabled": [c["model"] for c in calls if c["code"] == "model_not_enabled"],
                      "other_failures": [(c["model"], c["http"], c["code"]) for c in calls
                                         if c["http"] != 200 and c["code"] != "model_not_enabled"]}
    note(T, summary=res["summary"])
    save_result(T, res)
    print(json.dumps(res["summary"], indent=1))
    print(budget.summary())


if __name__ == "__main__":
    main()
