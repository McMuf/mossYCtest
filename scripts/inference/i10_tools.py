"""I-10 Tools on moss/fastlane-1 (Responses, raw httpx).
1. Function tool round trip: model calls get_order_status, we return a result, model answers.
2. moss_search tool over larkspur-faq: Moss runs the search; expect an mcp_call item and a grounded answer.
3. MCP: a public HTTPS MCP server (DeepWiki, no auth) asked about a public GitHub repo.
Run: python -m scripts.inference.i10_tools
"""
import json

from scripts.common import budget
from scripts.common.client import call, default_headers, note, rid, save_result

T = "i10_tools"
M = "moss/fastlane-1"


def post(label, body):
    budget.check("inference")
    r, lat, js = call(T, "POST", "/responses", dict(body, model=M), headers=default_headers({"X-Moss-Cache": "off"}),
                      extra_log={"label": label}, timeout=200)
    js = js or {}
    n_search = sum(1 for o in js.get("output", []) if o.get("type") == "mcp_call" and o.get("name") == "moss_search")
    budget.record_inference(T, M, js.get("usage"), retrieval=False, request_id=rid(r), note=label)
    for _ in range(n_search):
        budget._append({"ts": 0, "phase": "inference", "test_id": T, "model": "retrieval", "cost_usd": 0.0005,
                        "note": f"{label} moss_search retrieval"})
    return r, lat, js


def text_of(js):
    return "".join(c.get("text", "") for o in js.get("output", []) if o.get("type") == "message"
                   for c in o.get("content", []) or [])


def main():
    res = {}
    # 1. function tool round trip
    tools = [{"type": "function", "name": "get_order_status", "description": "Look up an order's shipping status.",
              "parameters": {"type": "object", "properties": {"order_id": {"type": "string"}}, "required": ["order_id"]}}]
    items = [{"role": "user", "content": "Where is my order A1?"}]
    r1, l1, j1 = post("function: turn 1", {"instructions": "You are the support agent for Acme.", "input": items, "tools": tools})
    calls = [o for o in j1.get("output", []) if o.get("type") == "function_call"]
    turn2 = None
    if calls:
        items = items + j1["output"] + [{"type": "function_call_output", "call_id": calls[0]["call_id"],
                                         "output": "Shipped on Nov 20 via UPS, arriving Nov 28."}]
        r2, l2, j2 = post("function: turn 2", {"instructions": "You are the support agent for Acme.", "input": items, "tools": tools})
        turn2 = {"http": r2.status_code, "text": text_of(j2), "ms": round(l2, 1)}
    res["function_tool"] = {"turn1_http": r1.status_code, "called": [(c.get("name"), c.get("arguments")) for c in calls],
                            "turn1_ms": round(l1, 1), "turn2": turn2,
                            "ok": bool(calls) and turn2 is not None and "28" in (turn2 or {}).get("text", "")}
    print("function tool:", json.dumps(res["function_tool"])[:400])

    # 2. moss_search
    r, lat, js = post("moss_search", {"instructions": "You are the support agent for Larkspur Outfitters.",
                                      "input": "How much does a zipper replacement cost and how long does it take?",
                                      "tools": [{"type": "moss_search", "indexes": ["larkspur-faq"], "top_k": 3,
                                                 "description": "Larkspur Outfitters policies and services."}]})
    mc = [o for o in js.get("output", []) if o.get("type") == "mcp_call"]
    res["moss_search"] = {"http": r.status_code, "ms": round(lat, 1), "searches": [(o.get("name"), o.get("arguments")) for o in mc],
                          "result_excerpt": (mc[0].get("output") or "")[:300] if mc else None, "text": text_of(js),
                          "retrieve_ms_header": r.headers.get("x-moss-retrieve-ms"),
                          "ok": "$32" in text_of(js) and "3 weeks" in text_of(js), "error": js.get("error")}
    print("moss_search:", json.dumps(res["moss_search"])[:600])

    # 3. MCP (public DeepWiki server)
    r, lat, js = post("mcp deepwiki", {"input": "Using the deepwiki tools, in one sentence: what is the GitHub repository psf/requests?",
                                       "tools": [{"type": "mcp", "server_label": "deepwiki",
                                                  "server_url": "https://mcp.deepwiki.com/mcp", "require_approval": "never"}],
                                       "max_output_tokens": 200})
    mc = [o for o in js.get("output", []) if o.get("type") == "mcp_call"]
    res["mcp"] = {"http": r.status_code, "ms": round(lat, 1), "calls": [(o.get("name"), str(o.get("arguments"))[:120]) for o in mc],
                  "text": text_of(js)[:300], "error": js.get("error"), "usage": js.get("usage")}
    print("mcp:", json.dumps(res["mcp"])[:600])
    note(T, result=res)
    save_result(T, res)
    print(budget.summary())


if __name__ == "__main__":
    main()
