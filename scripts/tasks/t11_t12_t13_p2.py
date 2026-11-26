"""Tasks P2.
T-11 BYOK error path: X-Moss-Provider-Key: sk-invalid with openai/gpt-6-luna (expect provider_key_rejected);
     the same fake key with moss-fast (docs: moss-* models don't take your key; is it ignored?).
T-12 Variance: the Bemidji 2020-census task 5x on moss-fast (answer stability, cost and duration spread).
T-13 Observability: environment.live_view=true (SDK-only field) -> live_url? `webhook` field (undocumented,
     seen as null on every task): is it accepted? Uses https://hook.moss-eval.invalid, which cannot resolve.
Default runtime check: limits with only max_cost_usd, per model; read the echoed max_runtime_seconds
     (docs: 1800 default, but 1200 on moss-fast and 3600 on moss-advanced). Cancelled at once.
Run: python -m scripts.tasks.t11_t12_t13_p2 [t11|t12|t13|defaults ...]
"""
import json
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

from scripts.common import tasks
from scripts.common.client import note, save_result

BEMIDJI = ("Using the English Wikipedia article for Bemidji, Minnesota, find the city's population in the 2020 census. "
           "Answer with just the number.")
URL = "https://en.wikipedia.org/wiki/Bemidji,_Minnesota"


def secs(t, a, b):
    try:
        return round((datetime.fromisoformat(t[b]) - datetime.fromisoformat(t[a])).total_seconds(), 1)
    except Exception:
        return None


def t11():
    T = "t11_byok"
    out = {}
    for label, model in (("fake key + openai/gpt-6-luna", "openai/gpt-6-luna"), ("fake key + moss-fast", "moss-fast")):
        code, js, r = tasks.create(T, tasks.body(BEMIDJI, start_url=URL, model=model, limits={"max_cost_usd": 0.05}),
                                   headers={"X-Moss-Provider-Key": "sk-invalid"})
        row = {"create_http": code, "create_error": (js or {}).get("error"), "byok_on_create": (js or {}).get("byok")}
        if code == 202:
            t, tl = tasks.poll(T, js["id"], interval=2, timeout=300)
            tasks.record(T, t, label)
            row.update({"status": t["status"], "error": t.get("error"), "byok": t.get("byok"),
                        "output_text": ((t.get("result") or {}).get("output_text") or "")[:200],
                        "cost": (t.get("usage") or {}).get("cost"), "seconds": secs(t, "created_at", "finished_at")})
        out[label] = row
        print(T, label, json.dumps(row)[:500])
    note(T, result=out)
    save_result(T, out)


def t12():
    T = "t12_variance"

    def one(i):
        code, js, r = tasks.create(T, tasks.body(BEMIDJI, start_url=URL, model="moss-fast", limits={"max_cost_usd": 0.20},
                                                 metadata={"run": i}))
        t, _ = tasks.poll(T, js["id"], interval=2)
        tasks.record(T, t, f"variance {i}")
        ans = ((t.get("result") or {}).get("output_text") or "").strip()
        return {"run": i, "id": t["id"], "status": t["status"], "answer": ans[:120],
                "correct": "14,574" in ans or "14574" in ans, "wall_s": secs(t, "created_at", "finished_at"),
                "total_usd": ((t.get("usage") or {}).get("cost") or {}).get("total_usd"),
                "steps": (t.get("usage") or {}).get("steps")}
    with ThreadPoolExecutor(5) as ex:
        rows = list(ex.map(one, range(5)))
    costs = [r["total_usd"] for r in rows if r["total_usd"] is not None]
    walls = [r["wall_s"] for r in rows if r["wall_s"] is not None]
    res = {"rows": rows, "distinct_answers": sorted({r["answer"] for r in rows}), "correct": sum(r["correct"] for r in rows),
           "cost": {"min": min(costs), "max": max(costs), "median": statistics.median(costs), "spread_x": round(max(costs) / min(costs), 2)},
           "wall_s": {"min": min(walls), "max": max(walls), "median": statistics.median(walls)}}
    for r in rows:
        print(T, r)
    print(T, json.dumps({k: v for k, v in res.items() if k != "rows"}))
    note(T, result=res)
    save_result(T, res)


def t13():
    T = "t13_observability"
    out = {}
    b = tasks.body(BEMIDJI, start_url=URL, model="moss-fast", limits={"max_cost_usd": 0.10})
    b["environment"]["live_view"] = True
    code, js, r = tasks.create(T, b)
    row = {"create_http": code, "create_error": (js or {}).get("error")}
    if code == 202:
        seen = {}

        def watch(task, t):
            if task.get("live_url") and "live_url_first_seen_s" not in seen:
                seen["live_url_first_seen_s"] = round(t, 1)
                seen["live_url_host"] = task["live_url"].split("/")[2] if "://" in task["live_url"] else "?"
        t, tl = tasks.poll(T, js["id"], interval=1, on_poll=watch)
        tasks.record(T, t, "live_view")
        row.update({"status": t["status"], "environment_echo": t.get("environment"), "live_url_at_end": bool(t.get("live_url")),
                    **seen, "trace_available": t.get("trace_available"), "video_available": t.get("video_available")})
    out["live_view"] = row
    print(T, "live_view", row)
    for label, wh in (("webhook as string", "https://hook.moss-eval.invalid/x"),
                      ("webhook as object", {"url": "https://hook.moss-eval.invalid/x"})):
        b = tasks.body(BEMIDJI, start_url=URL, model="moss-fast", limits={"max_cost_usd": 0.05})
        b["webhook"] = wh
        code, js, r = tasks.create(T, b)
        row = {"create_http": code, "error": (js or {}).get("error"), "webhook_echo": (js or {}).get("webhook")}
        if code == 202:
            tasks.cancel(T, js["id"])
            t, _ = tasks.poll(T, js["id"], interval=2, timeout=120)
            tasks.record(T, t, label)
            row["final_webhook"] = t.get("webhook")
        out[label] = row
        print(T, label, row)
    note(T, result=out)
    save_result(T, out)


def defaults():
    T = "t13_default_runtime"
    out = {}
    for model in ("moss-fast", "moss-balanced", "moss-advanced", None):
        b = {"goal": "Open https://en.wikipedia.org/wiki/Moss and tell me the first sentence.",
             "environment": {"type": "browser"}, "limits": {"max_cost_usd": 0.05}}
        if model:
            b["model"] = model
        code, js, r = tasks.create(T, b)
        echoed = (js or {}).get("limits")
        if code == 202:
            tasks.cancel(T, js["id"])
            t, _ = tasks.poll(T, js["id"], interval=2, timeout=120)
            tasks.record(T, t, f"default runtime {model}")
            got, _ = tasks.get(T, js["id"])
            out[model or "(no model)"] = {"model_echo": js.get("model"), "limits_on_create": echoed,
                                          "limits_on_get": got.get("limits"), "effort": js.get("effort")}
        else:
            out[model or "(no model)"] = {"http": code, "error": (js or {}).get("error")}
        print(T, model, out[model or "(no model)"])
    note(T, result=out)
    save_result(T, out)


if __name__ == "__main__":
    which = sys.argv[1:] or ["defaults", "t11", "t13", "t12"]
    for w in which:
        globals()[w]()
        time.sleep(1)
