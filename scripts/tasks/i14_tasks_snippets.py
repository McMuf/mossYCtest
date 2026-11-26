"""I-14 (Tasks page part): run the Tasks doc snippets.

The only edit: limits {"max_runtime_seconds": 600, "max_cost_usd": 2} -> {300, 0.25}, to respect the
budget rule (no task above $0.50). This is a budget edit, not a doc fix. tasks#04 and tasks#07 need
TASK_ID, which the docs say to set to the id from the create call; we set it to tasks#01's id.
Run: python -m scripts.tasks.i14_tasks_snippets
"""
import json
import os
import re
import subprocess
import time
from pathlib import Path

from scripts.common import budget, tasks
from scripts.common.client import ROOT, note, redact, save_result

T = "i14_docs_verbatim"
SN = ROOT / "docs_snippets" / "tasks"
OUT = ROOT / "docs_snippets" / "tasks_budget_edited"
JS_DIR = ROOT / "docs_snippets" / "js"
PY = str(ROOT / ".venv/bin/python")


def edit(code):
    new = code.replace('"max_runtime_seconds": 600, "max_cost_usd": 2', '"max_runtime_seconds": 300, "max_cost_usd": 0.25')
    new = new.replace("max_runtime_seconds: 600, max_cost_usd: 2", "max_runtime_seconds: 300, max_cost_usd: 0.25")
    assert new != code, "budget edit did not apply"
    return new


def run(cmd, cwd, env, timeout=420):
    t0 = time.time()
    try:
        p = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, timeout=timeout)
        return p.returncode, p.stdout, p.stderr, round(time.time() - t0, 1)
    except subprocess.TimeoutExpired:
        return -9, "", "TIMEOUT", round(time.time() - t0, 1)


def main():
    budget.check("tasks", need=0.75)
    OUT.mkdir(exist_ok=True)
    env = dict(os.environ)
    files = {p.name: p for p in SN.iterdir()}
    pick = lambda pre: next(p for n, p in files.items() if n.startswith(pre))
    results = {}

    # tasks#01 curl create
    f = OUT / pick("01_").name; f.write_text(edit(pick("01_").read_text()))
    rc, out, err, s = run(["bash", str(f)], ROOT, env)
    m = re.search(r'"id"\s*:\s*"(task_[0-9a-f]+)"', out)
    tid = m.group(1) if m else None
    results["tasks#01"] = {"lang": "bash", "rc": rc, "seconds": s, "ok": bool(tid) and '"status":"queued"' in out.replace(" ", ""),
                           "stdout": out[-1500:], "edit": "limits 600s/$2 -> 300s/$0.25 (budget)"}
    # wait for it with our poller, then run tasks#04 (status) and tasks#07 (files) verbatim
    if tid:
        task, _ = tasks.poll(T, tid, interval=3, timeout=420)
        tasks.record(T, task, "tasks#01 curl")
        env["TASK_ID"] = tid
        for key, pre in (("tasks#04", "04_"), ("tasks#07", "07_")):
            rc4, out4, err4, s4 = run(["bash", str(pick(pre))], ROOT, env)
            results[key] = {"lang": "bash", "rc": rc4, "seconds": s4, "ok": rc4 == 0 and '"error":{' not in out4.replace(" ", ""),
                            "stdout": out4[-1500:], "edit": "none (TASK_ID set as the docs instruct)"}
        results["tasks#01"]["final"] = tasks.summary(task)

    # tasks#02 python (SDK tasks.run)
    f = OUT / pick("02_").name; f.write_text(edit(pick("02_").read_text()))
    rc, out, err, s = run([PY, str(ROOT / "scripts/common/snippet_wrap.py"), T, str(f)], ROOT, env)
    results["tasks#02"] = {"lang": "python", "rc": rc, "seconds": s, "ok": rc == 0 and bool(out.strip()),
                           "stdout": out[-1500:], "stderr": err[-1500:], "edit": "limits (budget)"}
    # tasks#03 typescript
    f = JS_DIR / "tasks_03.ts"; f.write_text(edit(pick("03_").read_text()))
    rc, out, err, s = run(["npx", "tsx", str(f)], JS_DIR, env)
    results["tasks#03"] = {"lang": "typescript", "rc": rc, "seconds": s, "ok": rc == 0 and bool(out.strip()),
                           "stdout": out[-1500:], "stderr": err[-1500:], "edit": "limits (budget)"}

    # Ledger for SDK-run tasks: find their ids in the log and record server cost
    log = (ROOT / "logs" / f"{T}.jsonl").read_text()
    seen = set(re.findall(r"task_[0-9a-f]{32}", log)) - ({tid} if tid else set())
    for other in seen:
        t, _ = tasks.get(T, other)
        if t and t.get("goal", "").startswith("Find the opening hours"):
            tasks.record(T, t, "tasks#02/#03 sdk")
            results.setdefault("sdk_tasks", []).append(tasks.summary(t))
    for k, v in results.items():
        if k.startswith("tasks#"):
            note(T, kind="snippet_run", id=k, **{kk: vv for kk, vv in v.items() if kk != "final"})
            print(k, "OK" if v["ok"] else "FAIL", v["seconds"], "s |", redact(v["stdout"])[-300:].replace("\n", " "))
    path = ROOT / "results/raw" / f"{T}.json"
    prev = json.loads(path.read_text())
    prev["tasks_page"] = results
    save_result(T, prev)
    print(budget.summary())


if __name__ == "__main__":
    main()
