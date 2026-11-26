"""T-05 Cancel.
- running task: wait until running for ~8 s, cancel, time until `cancelled`, then cancel again (twice)
- finished task: cancel the T-01 task (completed) and compare before/after
- unknown id: cancel task_000... (error shape)
- queued task: covered in T-06 (tasks only queue once the concurrency limit is hit)
Billing after cancel is read from the final task object.
Run: python -m scripts.tasks.t05_cancel
"""
import json
import time

from scripts.common import tasks
from scripts.common.client import ROOT, note, save_result

T = "t05_cancel"
HEAVY = ("Open the Wikipedia article 'List of sovereign states'. For each of the first 40 countries listed, "
         "open that country's own Wikipedia article and record its capital and its population.")


def main():
    res = {}
    # running
    code, js, r = tasks.create(T, tasks.body(HEAVY, start_url="https://en.wikipedia.org/wiki/List_of_sovereign_states",
                                             model="moss-fast", limits={"max_cost_usd": 0.10}))
    tid = js["id"]
    t0 = time.time()
    while True:
        t, _ = tasks.get(T, tid)
        if t["status"] == "running" and time.time() - t0 > 8:
            break
        time.sleep(1)
    before = tasks.summary(t)
    tc = time.time()
    c1, j1 = tasks.cancel(T, tid)
    c2, j2 = tasks.cancel(T, tid)  # cancel twice, immediately
    final, timeline = tasks.poll(T, tid, interval=1)
    cancelled_after = round(time.time() - tc, 2)
    c3, j3 = tasks.cancel(T, tid)  # cancel after it ended
    tasks.record(T, final, "running-cancel")
    res["running"] = {"id": tid, "status_before": before["status"], "cost_before": before["cost"],
                      "cancel1": {"http": c1, "status": j1.get("status"), "cancel_requested": j1.get("cancel_requested")},
                      "cancel2_immediate": {"http": c2, "status": j2.get("status"),
                                            "cancel_requested": j2.get("cancel_requested")},
                      "seconds_until_cancelled": cancelled_after, "final_status": final["status"],
                      "final_error": final.get("error"), "final_cost": (final.get("usage") or {}).get("cost"),
                      "result_after_cancel": (final.get("result") or {}),
                      "cancel3_after_end": {"http": c3, "status": j3.get("status")}}
    # finished
    t01 = json.loads((ROOT / "results/raw/t01_happy_path.json").read_text())["summary"]["id"]
    b, _ = tasks.get(T, t01)
    c, j = tasks.cancel(T, t01)
    a, _ = tasks.get(T, t01)
    res["finished"] = {"id": t01, "http": c, "status_before": b["status"], "status_after": a["status"],
                       "cancel_requested_after": a.get("cancel_requested"),
                       "unchanged": {k: b.get(k) for k in ("status", "finished_at", "usage")} ==
                                    {k: a.get(k) for k in ("status", "finished_at", "usage")}}
    # unknown
    c, j = tasks.cancel(T, "task_" + "0" * 32)
    res["unknown_id"] = {"http": c, "body": j}
    note(T, result=res)
    save_result(T, res)
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
