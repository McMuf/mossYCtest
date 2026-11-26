"""I-11 Break it, small.
1. One burst of 12 concurrent fastlane requests (documented burst 10): expect some 429 + Retry-After;
   record x-ratelimit-* headers.
2. Wrong auth shapes (expect 401 authentication_error).
3. 5 MB body (expect 413), 33 indexes (expect 400), a nonexistent index, malformed JSON (expect 400).
4. One prompt over the 262,144-token window (expect 400 context_length_exceeded).
Every error body is checked for message/type/code and the HTTP status against the docs table.
Run: python -m scripts.inference.i11_break_it
"""
import asyncio
import base64
import json

import httpx

from scripts.common import budget
from scripts.common.client import PROJECT_ID, PROJECT_KEY, acall, call, default_headers, note, rid, save_result

T = "i11_break_it"
TINY = {"model": "moss/fastlane-1", "input": "Say OK.", "max_output_tokens": 16}


def shape(js):
    e = (js or {}).get("error") or {}
    return {"message": e.get("message"), "type": e.get("type"), "code": e.get("code"),
            "has_all": all(k in e for k in ("message", "type", "code"))}


async def burst(n=12):
    budget.check("inference")
    async with httpx.AsyncClient(timeout=60, http2=False) as c:
        rs = await asyncio.gather(*[acall(T, c, "POST", "/responses", TINY, headers=default_headers({"X-Moss-Cache": "off"}),
                                          extra_log={"burst_i": i}) for i in range(n)])
    rows = []
    for i, (r, lat, js) in enumerate(rs):
        if r is not None and r.status_code == 200:
            budget.record_inference(T, "moss/fastlane-1", (js or {}).get("usage"), request_id=rid(r), note="burst")
        h = r.headers if r is not None else {}
        rows.append({"i": i, "http": r.status_code if r is not None else None, "ms": round(lat, 1),
                     "retry_after": h.get("retry-after"), **{k: h.get(k) for k in h if k.startswith("x-ratelimit")},
                     **({"error": shape(js)} if r is not None and r.status_code != 200 else {})})
    return rows


def case(label, expect_http, expect_code=None, **kw):
    r, lat, js = call(T, "POST", kw.pop("path", "/responses"), extra_log={"case": label}, **kw)
    if r is not None and r.status_code == 200:
        budget.record_inference(T, "moss/fastlane-1", (js or {}).get("usage"), request_id=rid(r), note=label)
    s = shape(js) if r is not None and r.status_code != 200 else {}
    ok = r is not None and r.status_code == expect_http and (expect_code is None or s.get("code") == expect_code)
    row = {"case": label, "expected": f"{expect_http} {expect_code or ''}".strip(), "http": r.status_code if r is not None else None,
           **s, "verdict": "CONFIRMED" if ok else "DISCREPANCY", "request_id": rid(r) if r is not None else None,
           "body_if_not_json": None if js is not None or r is None else r.text[:300]}
    print(f"{row['verdict']:11} {label:44} {row['http']} {s.get('type') or ''}/{s.get('code') or ''} {(s.get('message') or '')[:80]}")
    return row


def main():
    res = {}
    res["burst"] = asyncio.run(burst(12))
    codes = [r["http"] for r in res["burst"]]
    print("burst statuses:", codes)
    for r in res["burst"]:
        print("  ", {k: v for k, v in r.items() if k != "error"}, (r.get("error") or {}).get("message", ""))
    asyncio.run(asyncio.sleep(3))

    ct = {"Content-Type": "application/json"}
    good = f"{PROJECT_ID}:{PROJECT_KEY}"
    auth = [
        ("auth: no Authorization header", ct),
        ("auth: 'Bearer ' empty", {**ct, "Authorization": "Bearer "}),
        ("auth: project key only (no id, no colon)", {**ct, "Authorization": f"Bearer {PROJECT_KEY}"}),
        ("auth: project id only", {**ct, "Authorization": f"Bearer {PROJECT_ID}"}),
        ("auth: right id, wrong key", {**ct, "Authorization": f"Bearer {PROJECT_ID}:moss_wrongwrongwrong"}),
        ("auth: wrong id, right key", {**ct, "Authorization": f"Bearer 00000000-0000-0000-0000-000000000000:{PROJECT_KEY}"}),
        ("auth: key:id swapped", {**ct, "Authorization": f"Bearer {PROJECT_KEY}:{PROJECT_ID}"}),
        ("auth: missing 'Bearer' prefix", {**ct, "Authorization": good}),
        ("auth: HTTP Basic id:key", {**ct, "Authorization": "Basic " + base64.b64encode(good.encode()).decode()}),
        ("auth: x-api-key header instead", {**ct, "x-api-key": good}),
    ]
    rows = [case(l, 401, None, json_body=TINY, headers=h) for l, h in auth]

    budget.check("inference")
    big = json.dumps(dict(TINY, input="a " * (5 * 1024 * 1024 // 2)))
    rows.append(case("5 MB body", 413, None, content=big, headers=default_headers()))
    rows.append(case("33 indexes", 400, None, json_body=TINY,
                     headers=default_headers({"X-Moss-Indexes": ",".join(f"idx{i}" for i in range(33)), "X-Moss-Cache": "off"})))
    rows.append(case("1 nonexistent index (docs: unspecified)", 200, None, json_body=TINY,
                     headers=default_headers({"X-Moss-Indexes": "no-such-index-xyz", "X-Moss-Cache": "off"})))
    rows.append(case("malformed JSON", 400, None, content='{"model": "moss/fastlane-1", "input": "hi"', headers=default_headers()))
    rows.append(case("missing input", 400, None, json_body={"model": "moss/fastlane-1"}, headers=default_headers()))
    rows.append(case("unknown model on chat", 400, "model_not_found", path="/chat/completions",
                     json_body={"model": "nope/nope", "messages": [{"role": "user", "content": "hi"}]}, headers=default_headers()))
    # context overflow: ~280k one-token words, ~1.5 MB (< 4 MB)
    budget.check("inference", need=0.08)
    long_input = "hello " * 280_000
    rows.append(case("prompt over 262,144 tokens", 400, "context_length_exceeded",
                     json_body={"model": "moss/fastlane-1", "input": long_input, "max_output_tokens": 16},
                     headers=default_headers({"X-Moss-Cache": "off"}), timeout=180))
    res["errors"] = rows
    res["all_error_bodies_have_message_type_code"] = all(r.get("has_all") for r in rows if r["http"] and r["http"] >= 400)
    note(T, result={"burst_codes": codes, "errors": rows})
    save_result(T, res)
    print("all error bodies have message/type/code:", res["all_error_bodies_have_message_type_code"])
    print(budget.summary())


if __name__ == "__main__":
    main()
