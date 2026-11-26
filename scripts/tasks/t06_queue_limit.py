"""T-06 Queue limit (+ T-05 queued-cancel case).
Submit 21 tiny moss-fast tasks back to back (cap $0.01 / 60 s each). Docs: max 20 queued per
project, the 21st returns 429 too_many_queued_tasks. Snapshot how many are running vs queued,
cancel one queued task if any (expect immediate `cancelled`), then cancel everything.
Run: python -m scripts.tasks.t06_queue_limit
"""
import json
import time

from scripts.common import budget, tasks
from scripts.common.client import note, save_result

T = "t06_queue_limit"
GOAL = "Open https://en.wikipedia.org/wiki/Moss and tell me the first sentence of the article."
N = 21


def main():
    budget.check("tasks", need=0.5)
    creates = []
    t0 = time.time()
    for i in range(N):
        code, js, r = tasks.create(T, tasks.body(GOAL, model="moss-fast",
                                                 limits={"max_cost_usd": 0.01, "max_runtime_seconds": 60},
                                                 metadata={"n": i + 1}), check_budget=False)
        creates.append({"n": i + 1, "http": code, "id": (js or {}).get("id"), "status": (js or {}).get("status"),
                        "error": (js or {}).get("error"), "retry_after": r.headers.get("retry-after") if r else None,
                        "t": round(time.time() - t0, 3)})
        print(creates[-1])
    ids = [c["id"] for c in creates if c["id"]]
    snap = {}
    for tid in ids:
        t, _ = tasks.get(T, tid)
        snap[tid] = t["status"]
    counts = {s: list(snap.values()).count(s) for s in set(snap.values())}
    print("snapshot after submit:", counts)
    queued_cancel = None
    q = [tid for tid, s in snap.items() if s == "queued"]
    if q:
        tq = time.time()
        c, j = tasks.cancel(T, q[0])
        queued_cancel = {"id": q[0], "http": c, "status_in_cancel_response": j.get("status"),
                         "ms": round((time.time() - tq) * 1000)}
    for tid in ids:
        tasks.cancel(T, tid)
    finals = []
    for tid in ids:
        t, _ = tasks.poll(T, tid, interval=2, timeout=180)
        tasks.record(T, t, "queue")
        finals.append({"id": tid, "status": t["status"], "error": t.get("error"),
                       "total_usd": ((t.get("usage") or {}).get("cost") or {}).get("total_usd"),
                       "started_at": t.get("started_at"), "finished_at": t.get("finished_at")})
    res = {"creates": creates, "snapshot_counts": counts, "queued_cancel": queued_cancel, "finals": finals,
           "got_429": any(c["http"] == 429 for c in creates),
           "max_running_at_snapshot": counts.get("running", 0),
           "total_usd": round(sum(f["total_usd"] or 0 for f in finals), 6)}
    note(T, result=res)
    save_result(T, res)
    print(json.dumps({k: v for k, v in res.items() if k not in ("creates", "finals")}, indent=1))


if __name__ == "__main__":
    main()
