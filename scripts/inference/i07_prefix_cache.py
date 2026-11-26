"""I-07 Prefix cache: a long shared system prompt (~3k tokens), 6 different questions, reply cache off.
Read usage.input_tokens_details.cached_tokens (Responses) and prompt_tokens_details.cached_tokens (Chat).
Docs: on moss/fastlane-1 a repeated system prompt bills at the cached input price ($0.03 vs $0.25 / 1M).
Run: python -m scripts.inference.i07_prefix_cache
"""
import json
import time

from scripts.common import budget
from scripts.common.client import ROOT, call, default_headers, note, rid, save_result

T = "i07_prefix_cache"
docs = json.loads((ROOT / "results/raw/probe_index_create.json").read_text())["larkspur_docs"]
POLICY = "\n".join(f"- {d['text']}" for d in docs)
SYSTEM = ("You are the support agent for Larkspur Outfitters. Use only this policy handbook.\n\n"
          + (POLICY + "\n") * 2)  # repeated twice to get a few thousand tokens
QS = ["How long do refunds take?", "Do you ship fuel to Canada?", "What does a zipper repair cost?",
      "When is the gear swap?", "How much is tent rental?", "Do you accept crypto?"]


def main():
    rows = []
    for i, q in enumerate(QS):
        budget.check("inference")
        if i % 2 == 0:
            r, lat, js = call(T, "POST", "/responses",
                              {"model": "moss/fastlane-1", "instructions": SYSTEM, "input": q, "max_output_tokens": 60},
                              headers=default_headers({"X-Moss-Cache": "off"}), extra_log={"api": "responses"})
            u = js["usage"]; cached = u["input_tokens_details"]["cached_tokens"]; inp = u["input_tokens"]
        else:
            r, lat, js = call(T, "POST", "/chat/completions",
                              {"model": "moss/fastlane-1", "max_tokens": 60,
                               "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": q}]},
                              headers=default_headers({"X-Moss-Cache": "off"}), extra_log={"api": "chat"})
            u = js["usage"]; cached = (u.get("prompt_tokens_details") or {}).get("cached_tokens"); inp = u["prompt_tokens"]
        cost = budget.record_inference(T, "moss/fastlane-1", u, request_id=rid(r))
        rows.append({"i": i, "api": "responses" if i % 2 == 0 else "chat", "input_tokens": inp, "cached_tokens": cached,
                     "cached_pct": round(100 * (cached or 0) / inp, 1) if inp else None, "ms": round(lat, 1),
                     "cost_usd": round(cost, 7), "request_id": rid(r)})
        print(rows[-1])
        time.sleep(0.5)
    first = rows[0]
    later = rows[1:]
    res = {"system_prompt_chars": len(SYSTEM), "rows": rows,
           "first_call_cost": first["cost_usd"], "later_median_cached_pct": sorted(r["cached_pct"] for r in later)[len(later) // 2],
           "cost_if_uncached_each": round(first["input_tokens"] * 0.25 / 1e6, 7)}
    note(T, result=res)
    save_result(T, res)
    print(budget.summary())


if __name__ == "__main__":
    main()
