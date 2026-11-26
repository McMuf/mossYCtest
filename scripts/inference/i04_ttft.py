"""I-04 Time to first token.

Streams POST /responses with the reply cache off (X-Moss-Cache: off), sequentially, on one
warm keep-alive connection. TTFT = time from sending the request to the first
response.output_text.delta event, measured on the client.
Configurations: fastlane no index (30), fastlane + larkspur-faq index (30),
anthropic/claude-haiku-5.5 (10), openai/gpt-6-luna (10), all on the Moss key.
Baseline: 10x GET /models with curl timing (DNS, TCP connect, TLS, first byte).
Run: python -m scripts.inference.i04_ttft
"""
import json
import platform
import subprocess
import time

import httpx
from pathlib import Path

from scripts.common import budget
from scripts.common.client import BASE, PROJECT_ID, PROJECT_KEY, note, save_result, stats, stream

T = "i04_ttft"
INSTR = "You are the support agent for Larkspur Outfitters. Answer in one or two sentences."
Q = "How many days do I have to return an item?"
# (name, model, index, runs, extra body). max_output_tokens 80 unless overridden.
CONFIGS = [
    ("fastlane_no_index", "moss/fastlane-1", None, 30, {}),
    ("fastlane_with_index", "moss/fastlane-1", "larkspur-faq", 30, {}),
    ("haiku_5.5_moss_key", "anthropic/claude-haiku-5.5", None, 10, {}),
    # First run used max_output_tokens 80: luna spent all 80 on reasoning and returned no text
    # (response.incomplete, reasoning_tokens 80). Kept in the log; re-run below with room to answer.
    ("gpt-6-luna_moss_key", "openai/gpt-6-luna", None, 10, {}),
    ("gpt-6-luna_max400", "openai/gpt-6-luna", None, 10, {"max_output_tokens": 400}),
    ("gpt-6-luna_effort_low", "openai/gpt-6-luna", None, 10, {"max_output_tokens": 400, "reasoning": {"effort": "low"}}),
]


def baseline():
    fmt = '{"dns":%{time_namelookup},"connect":%{time_connect},"tls":%{time_appconnect},' \
          '"ttfb":%{time_starttransfer},"total":%{time_total},"code":%{http_code}}'
    runs = []
    for i in range(10):
        out = subprocess.run(["curl", "-s", "-o", "/dev/null", "-w", fmt, f"{BASE}/models",
                              "-H", f"Authorization: Bearer {PROJECT_ID}:{PROJECT_KEY}"],
                             capture_output=True, text=True).stdout
        d = {k: (v * 1000 if k != "code" else v) for k, v in json.loads(out).items()}
        d["tcp_rtt_ms"] = d["connect"] - d["dns"]  # one TCP handshake ~ one network round trip
        runs.append(d)
        note(T, kind="baseline_models", run=i, timing_ms=d)
        time.sleep(0.3)
    return runs


def main():
    import sys
    only = set(sys.argv[1:])
    prev_path = Path(__file__).resolve().parents[2] / "results/raw" / f"{T}.json"
    if only and prev_path.exists():
        res = json.loads(prev_path.read_text())
        return run_configs(res, only)
    res = {"client": {"platform": platform.platform(), "python": platform.python_version(),
                      "where": "Daniel's laptop (macOS), home internet; city not recorded",
                      "started": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}}
    b = baseline()
    res["baseline_models"] = {k: stats([r[k] for r in b]) for k in ("tcp_rtt_ms", "tls", "ttfb", "total")}
    print("baseline GET /models:", json.dumps(res["baseline_models"]))

    res["configs"] = {}
    run_configs(res, set())


def run_configs(res, only):
    client = httpx.Client(timeout=60)
    for name, model, index, n, extra in CONFIGS:
        if only and name not in only:
            continue
        runs = []
        for i in range(n):
            budget.check("inference")
            hdr = {"X-Moss-Cache": "off"}
            if index:
                hdr["X-Moss-Indexes"] = index
            o = stream(T, "/responses", {"model": model, "instructions": INSTR, "input": Q,
                                         "max_output_tokens": 80, **extra},
                       headers=hdr, client=client, extra_log={"config": name, "run": i})
            u = o.get("usage") or {}
            retr_ms = o["headers"].get("x-moss-retrieve-ms")
            budget.record_inference(T, model, u, retrieval=bool(index), request_id=o["headers"].get("x-moss-request-id"),
                                    note=name)
            runs.append({"run": i, "status": o["status"], "ttft_ms": o["ttft_ms"], "first_event_ms": o["first_event_ms"],
                         "headers_ms": o.get("headers_ms"), "total_ms": o["total_ms"],
                         "output_tokens": u.get("output_tokens"), "input_tokens": u.get("input_tokens"),
                         "cached_tokens": (u.get("input_tokens_details") or {}).get("cached_tokens"),
                         "retrieve_ms": float(retr_ms) if retr_ms else None,
                         "request_id": o["headers"].get("x-moss-request-id"), "error": o.get("error_body") or o.get("error_event"),
                         "text": o["text"][:160]})
            time.sleep(0.6)
        ok = [r for r in runs if r["status"] == 200 and r["ttft_ms"]]
        summ = {"n_ok": len(ok), "n": n, "ttft": stats([r["ttft_ms"] for r in ok]),
                "ttft_excl_first": stats([r["ttft_ms"] for r in ok[1:]]),
                "total": stats([r["total_ms"] for r in ok]), "output_tokens": stats([r["output_tokens"] for r in ok]),
                "retrieve_ms": stats([r["retrieve_ms"] for r in ok]),
                "errors": [r["error"] for r in runs if r["status"] != 200][:3]}
        res["configs"][name] = {"model": model, "index": index, "summary": summ, "runs": runs}
        print(f"{name:22} ok {len(ok)}/{n}  TTFT {summ['ttft']}  total {summ['total']['median'] if ok else '-'}"
              f"  retrieve_ms {summ['retrieve_ms']}")
    note(T, summary={k: v["summary"] for k, v in res["configs"].items()}, baseline=res["baseline_models"])
    save_result(T, res)
    print(budget.summary())


if __name__ == "__main__":
    main()
