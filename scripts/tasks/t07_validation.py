"""T-07 Validation on POST /tasks. Every case should be rejected before a task is created.
Any case that unexpectedly returns 202 is cancelled at once and recorded as a discrepancy.
Run: python -m scripts.tasks.t07_validation
"""
import json

from scripts.common import tasks
from scripts.common.client import note, save_result

T = "t07_validation"
OK_GOAL = "Open https://en.wikipedia.org/wiki/Moss and tell me the first sentence."
base = lambda **kw: {**{"goal": OK_GOAL, "environment": {"type": "browser"},
                        "limits": {"max_cost_usd": 0.05, "max_runtime_seconds": 60}, "model": "moss-fast"}, **kw}
CASES = [
    ("environment.type = desktop", base(environment={"type": "desktop"}), 400),
    ("missing goal", {k: v for k, v in base().items() if k != "goal"}, 400),
    ("goal 20,001 chars", base(goal="a" * 20001), 400),
    ("goal exactly 20,000 chars (boundary, should pass validation)", None, None),  # not sent: would create a task
    ("unknown top-level field", base(colour="blue"), 400),
    ("start_url file://", base(environment={"type": "browser", "start_url": "file:///etc/passwd"}), 400),
    ("start_url javascript:", base(environment={"type": "browser", "start_url": "javascript:alert(1)"}), 400),
    ("start_url ftp://", base(environment={"type": "browser", "start_url": "ftp://ftp.example.com/"}), 400),
    ("max_runtime_seconds 59", base(limits={"max_runtime_seconds": 59, "max_cost_usd": 0.05}), 400),
    ("max_runtime_seconds 7201", base(limits={"max_runtime_seconds": 7201, "max_cost_usd": 0.05}), 400),
    ("max_cost_usd 0.001", base(limits={"max_runtime_seconds": 60, "max_cost_usd": 0.001}), 400),
    ("max_cost_usd 51", base(limits={"max_runtime_seconds": 60, "max_cost_usd": 51}), 400),
    ("output_schema type array", base(output_schema={"type": "array", "items": {"type": "string"}}), 400),
    ("unknown model", base(model="moss-turbo"), 400),
    ("effort = extreme", base(effort="extreme"), 400),
    ("body over 256 KiB (in metadata)", base(metadata={"pad": "x" * (260 * 1024)}), 413),
    ("goal not a string", base(goal=123), 400),
    ("limits as string", base(limits="cheap"), 400),
]


def main():
    rows = []
    for label, body, expect in CASES:
        if body is None:
            continue
        code, js, r = tasks.create(T, body, check_budget=False)
        err = (js or {}).get("error") or {}
        created = code == 202
        if created:
            tasks.cancel(T, js["id"])
            t, _ = tasks.poll(T, js["id"], interval=2, timeout=120)
            tasks.record(T, t, f"unexpectedly created: {label}")
        row = {"case": label, "expected": expect, "http": code, "type": err.get("type"), "code": err.get("code"),
               "message": err.get("message"), "has_request_id": "request_id" in err,
               "verdict": "CONFIRMED" if code == expect else ("DISCREPANCY (task created!)" if created else "DISCREPANCY"),
               "task_id": (js or {}).get("id") if created else None}
        rows.append(row)
        print(f"{row['verdict']:28} {label:40} {code} {err.get('code') or ''}: {(err.get('message') or '')[:100]}")
    note(T, rows=rows)
    save_result(T, {"rows": rows})


if __name__ == "__main__":
    main()
