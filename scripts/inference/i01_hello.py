"""I-01 Hello world on POST /responses with raw httpx."""
from scripts.common import budget
from scripts.common.client import call, note, rid, save_result

T = "i01_hello"
budget.check("inference")
body = {"model": "moss/fastlane-1", "instructions": "You are the support agent for Acme.",
        "input": "Do you ship to Canada?"}
r, lat, js = call(T, "POST", "/responses", body)
usage = (js or {}).get("usage")
cost = budget.record_inference(T, "moss/fastlane-1", usage, request_id=rid(r))
keep = {k: v for k, v in r.headers.items() if k.startswith("x-") or k in ("retry-after", "content-type")}
res = {"status": r.status_code, "latency_ms": round(lat, 1), "headers": keep, "usage": usage,
       "model": (js or {}).get("model"), "output_text_present": "output_text" in (js or {}),
       "output_text": (js or {}).get("output_text") or str((js or {}).get("output"))[:500],
       "top_level_keys": sorted((js or {}).keys()), "cost_usd": cost, "request_id": rid(r)}
note(T, result=res)
save_result(T, res)
import json; print(json.dumps(res, indent=2)); print(budget.summary())
