"""Inference P2.
I-13 Steady load: 2 requests/s for 60 s on moss/fastlane-1 (streamed, cache off, max 40 output tokens).
     Latency over time and any errors. 120 requests = the documented sustained limit of 120/min.
I-12 Early stop: stream a long answer and close the connection after ~40 characters, 3 times.
     Request ids and times are recorded so the Usage page can be checked for what was billed.
Run: python -m scripts.inference.i12_i13_p2 [i13|i12]
"""
import json
import sys
import threading
import time

import httpx

from scripts.common import budget
from scripts.common.client import note, save_result, stats, stream

QS = ["How long do refunds take?", "When is the gear swap?", "How much is tent rental?", "Do you ship to PO boxes?"]


def i13():
    T = "i13_steady_load"
    budget.check("inference", need=0.06)
    rows, lock = [], threading.Lock()
    client = httpx.Client(timeout=60, limits=httpx.Limits(max_connections=20))
    t0 = time.time()

    def fire(i):
        o = stream(T, "/responses", {"model": "moss/fastlane-1", "instructions": "You are the support agent for Larkspur Outfitters.",
                                     "input": QS[i % 4] + f" (#{i})", "max_output_tokens": 40},
                   headers={"X-Moss-Cache": "off"}, client=client, extra_log={"i": i})
        u = o.get("usage") or {}
        if o["status"] == 200:
            budget.record_inference(T, "moss/fastlane-1", u, request_id=o["headers"].get("x-moss-request-id"))
        with lock:
            rows.append({"i": i, "sent_s": round(sent - t0, 2), "status": o["status"], "ttft_ms": o["ttft_ms"],
                         "total_ms": o["total_ms"], "remaining": o["headers"].get("x-ratelimit-remaining-requests"),
                         "retry_after": o["headers"].get("retry-after"), "error": o.get("error_body")})
    threads = []
    for i in range(120):
        target = t0 + i * 0.5
        time.sleep(max(0, target - time.time()))
        sent = time.time()
        th = threading.Thread(target=fire, args=(i,))
        th.start()
        threads.append(th)
    for th in threads:
        th.join()
    rows.sort(key=lambda r: r["i"])
    ok = [r for r in rows if r["status"] == 200]
    windows = {f"{w * 10}-{w * 10 + 10}s": stats([r["ttft_ms"] for r in ok if w * 10 <= r["sent_s"] < w * 10 + 10]) for w in range(6)}
    res = {"n": len(rows), "ok": len(ok), "errors": [r for r in rows if r["status"] != 200],
           "status_counts": {s: sum(1 for r in rows if r["status"] == s) for s in {r["status"] for r in rows}},
           "ttft": stats([r["ttft_ms"] for r in ok]), "total": stats([r["total_ms"] for r in ok]), "ttft_by_10s": windows,
           "rows": rows}
    note(T, result={k: v for k, v in res.items() if k != "rows"})
    save_result(T, res)
    print(T, json.dumps({k: v for k, v in res.items() if k not in ("rows", "errors")}, indent=1))
    for e in res["errors"][:5]:
        print("  error:", e)


def i12():
    T = "i12_early_stop"
    rows = []
    for i in range(3):
        budget.check("inference")
        started = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        o = stream(T, "/responses", {"model": "moss/fastlane-1", "max_output_tokens": 800,
                                     "input": f"Write a 600-word essay about the history of canoes. (variant {i})"},
                   headers={"X-Moss-Cache": "off"}, stop_after_chars=40, extra_log={"run": i})
        # Usage is not known for a stream we closed; record a conservative estimate (800 output tokens).
        budget._append({"ts": time.time(), "phase": "inference", "test_id": T, "model": "moss/fastlane-1",
                        "cost_usd": 800 * 1.75 / 1e6 + 40 * 0.25 / 1e6, "note": "early stop, upper-bound estimate",
                        "request_id": o["headers"].get("x-moss-request-id")})
        rows.append({"run": i, "started_utc": started, "request_id": o["headers"].get("x-moss-request-id"),
                     "chars_received": len(o["text"]), "stopped_early": o["stopped_early"], "ttft_ms": o["ttft_ms"],
                     "closed_after_ms": o["total_ms"]})
        print(T, rows[-1])
        time.sleep(1)
    res = {"rows": rows, "todo": "Check the portal Usage page for these request ids / times: were ~10 or ~800 output "
                                 "tokens billed per request? Upper-bound cost was booked in the ledger."}
    note(T, result=res)
    save_result(T, res)


if __name__ == "__main__":
    for w in (sys.argv[1:] or ["i12", "i13"]):
        globals()[w]()
    print(budget.summary())
