"""T-04 Limits.
(1) max_runtime_seconds 60 on a long task (moss-fast, cap $0.25): expect failed/time_limit; wall vs limit.
(2) max_cost_usd 0.01 on the same heavy task (default model moss-balanced): expect budget_exceeded;
    record billed cost vs the cap (docs: in-flight calls still bill, so it can overshoot).
Run: python -m scripts.tasks.t04_limits
"""
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

from scripts.common import tasks
from scripts.common.client import note, save_result

T = "t04_limits"
HEAVY = ("Open the Wikipedia article 'List of sovereign states'. For each of the first 40 countries listed, "
         "open that country's own Wikipedia article and record its capital and its population. Return a table "
         "with all 40 rows.")
URL = "https://en.wikipedia.org/wiki/List_of_sovereign_states"


def secs(t, a, b):
    try:
        return round((datetime.fromisoformat(t[b]) - datetime.fromisoformat(t[a])).total_seconds(), 1)
    except Exception:
        return None


def run(case):
    if case == "runtime_60s":
        b = tasks.body(HEAVY, start_url=URL, model="moss-fast",
                       limits={"max_runtime_seconds": 60, "max_cost_usd": 0.25})
    else:
        b = tasks.body(HEAVY, start_url=URL, limits={"max_runtime_seconds": 300, "max_cost_usd": 0.01})
    code, js, r = tasks.create(T, b)
    task, timeline = tasks.poll(T, js["id"], interval=2)
    cost = tasks.record(T, task, case)
    s = tasks.summary(task)
    out = {"case": case, "limits": b["limits"], "model": s["model"], "status": s["status"], "error": s["error"],
           "wall_s": secs(task, "created_at", "finished_at"), "run_s": secs(task, "started_at", "finished_at"),
           "cost": s["cost"], "total_usd": cost, "steps": s["steps"], "model_calls": s["model_calls"],
           "output_text": s["output_text"][:400], "timeline": timeline, "id": s["id"]}
    if case == "cost_0.01":
        out["overshoot_x"] = round((s["cost"] or {}).get("model_usd", 0) / 0.01, 2)
    note(T, result=out)
    print(json.dumps({k: v for k, v in out.items() if k != "timeline"}, indent=1))
    return out


def main():
    with ThreadPoolExecutor(2) as ex:
        res = list(ex.map(run, ["runtime_60s", "cost_0.01"]))
    save_result(T, {"results": res})


if __name__ == "__main__":
    main()
