"""Helpers for the Tasks API over raw httpx: create, poll with a status timeline, cancel, files.

Every request is logged by client.call. Every finished task is written to the ledger with
its server-reported usage.cost.total_usd. Default caps: $0.25, 300 s (never above $0.50).
"""
import time

import httpx

from . import budget
from .client import call, note

DEFAULT_LIMITS = {"max_runtime_seconds": 300, "max_cost_usd": 0.25}
MAX_CAP = 0.50
_http = httpx.Client(timeout=60)


class TasksNotEnabled(RuntimeError):
    pass


def body(goal, start_url=None, model=None, limits=None, output_schema=None, **extra):
    lim = dict(DEFAULT_LIMITS, **(limits or {}))
    assert lim["max_cost_usd"] <= MAX_CAP, "cap above $0.50 needs Daniel's OK"
    env = {"type": "browser"}
    if start_url:
        env["start_url"] = start_url
    b = {"goal": goal, "environment": env, "limits": lim}
    if model:
        b["model"] = model
    if output_schema:
        b["output_schema"] = output_schema
    b.update(extra)
    return b


def create(test_id, b, headers=None, check_budget=True):
    """POST /tasks. Returns (status_code, task json or error json, response)."""
    if check_budget:
        cap = (b.get("limits") or {}).get("max_cost_usd", 2) if isinstance(b, dict) else 0.25
        budget.check("tasks", need=min(cap, 0.25))
    from .client import default_headers
    h = default_headers(headers)
    r, lat, js = call(test_id, "POST", "/tasks", b, headers=h, client=_http)
    if r is not None and r.status_code == 403 and "tasks_not_enabled" in r.text:
        note(test_id, finding="tasks_not_enabled", body=js)
        raise TasksNotEnabled(r.text)
    return (r.status_code if r is not None else None), js, r


def get(test_id, task_id):
    r, lat, js = call(test_id, "GET", f"/tasks/{task_id}", client=_http)
    return js, r


def poll(test_id, task_id, interval=2.0, timeout=900, on_poll=None):
    """Poll until finished. Returns (task, timeline). timeline: list of (t_since_start, status)."""
    t0 = time.time()
    timeline, last = [], None
    task = None
    while time.time() - t0 < timeout:
        task, r = get(test_id, task_id)
        st = (task or {}).get("status")
        if st != last:
            timeline.append({"t": round(time.time() - t0, 2), "status": st})
            last = st
        if on_poll:
            on_poll(task, time.time() - t0)
        if st in ("completed", "failed", "cancelled"):
            break
        time.sleep(interval)
    return task, timeline


def cancel(test_id, task_id):
    r, lat, js = call(test_id, "POST", f"/tasks/{task_id}/cancel", client=_http)
    return (r.status_code if r is not None else None), js


def files(test_id, task_id):
    r, lat, js = call(test_id, "GET", f"/tasks/{task_id}/files", client=_http)
    return (r.status_code if r is not None else None), js


def file_content(test_id, task_id, path):
    r, lat, js = call(test_id, "GET", f"/tasks/{task_id}/files/{path}", client=_http)
    return r


def record(test_id, task, note_=""):
    if task and task.get("id"):
        return budget.record_task(test_id, task, note_)
    return 0.0


def durations(timeline, task):
    """Seconds in each status from the poll timeline, plus server timestamps."""
    out = {}
    for a, b in zip(timeline, timeline[1:]):
        out[a["status"]] = round(out.get(a["status"], 0) + b["t"] - a["t"], 2)
    out["observed_total"] = timeline[-1]["t"] if timeline else None
    out["server"] = {k: task.get(k) for k in ("created_at", "started_at", "finished_at")} if task else {}
    return out


def summary(task):
    if not task:
        return {}
    u = task.get("usage") or {}
    return {"id": task.get("id"), "status": task.get("status"), "model": task.get("model"),
            "error": task.get("error"), "output_text": ((task.get("result") or {}).get("output_text") or "")[:1500],
            "output": (task.get("result") or {}).get("output"), "verification": task.get("verification"),
            "cost": u.get("cost"), "cost_usd": u.get("cost_usd"), "steps": u.get("steps"),
            "model_calls": u.get("model_calls"), "browser_seconds": u.get("browser_seconds"),
            "limits": task.get("limits"), "cancel_requested": task.get("cancel_requested"),
            "trace_available": task.get("trace_available"), "live_url": task.get("live_url"),
            "created_at": task.get("created_at"), "started_at": task.get("started_at"),
            "finished_at": task.get("finished_at")}
