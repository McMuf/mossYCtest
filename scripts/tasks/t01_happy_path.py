"""T-00 access check + T-01 happy path (same task).
Goal: "Open https://example.com and tell me the page heading", cap $0.10, polled every 2 s.
Records time in each status, the answer, and the usage.cost breakdown.
Run: python -m scripts.tasks.t01_happy_path
"""
import json

from scripts.common import tasks
from scripts.common.client import note, save_result

T = "t01_happy_path"


def main():
    b = tasks.body("Open https://example.com and tell me the page heading",
                   limits={"max_cost_usd": 0.10, "max_runtime_seconds": 300})
    try:
        code, js, r = tasks.create(T, b)
    except tasks.TasksNotEnabled as e:
        save_result(T, {"access": "tasks_not_enabled", "body": str(e)})
        print("T-00: 403 tasks_not_enabled. STOP Tasks phase.")
        return
    print("T-00 create:", code, {k: js.get(k) for k in ("id", "status", "model", "limits")} if js else js)
    if code != 202:
        save_result(T, {"access": f"create returned {code}", "body": js})
        return
    created_echo = {k: js.get(k) for k in ("status", "model", "limits", "effort", "environment")}
    task, timeline = tasks.poll(T, js["id"], interval=2)
    cost = tasks.record(T, task)
    res = {"access": "ok (202)", "create_echo": created_echo, "timeline": timeline,
           "durations": tasks.durations(timeline, task), "summary": tasks.summary(task),
           "usage_full": task.get("usage"), "correct": "Example Domain" in json.dumps(task.get("result"))}
    note(T, result=res)
    save_result(T, res)
    print(json.dumps(res, indent=2)[:4000])
    print("billed", cost)


if __name__ == "__main__":
    main()
