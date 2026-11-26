"""T-03 Model comparison: the same 5 tasks on moss-fast, moss-balanced, moss-advanced.

Each task capped at $0.20 / 300 s. Correctness is checked here against ground truth fetched
independently (not the agent's own claim):
  a  Wikipedia fact: Bemidji, MN 2020 census population = 14,574 (Wikipedia infobox, fetched 2026-11-26)
  b  two-step: latest psf/requests release = v2.34.2, published 2026-05-14 (GitHub API, fetched 2026-11-26)
  c  form fill: httpbin.org/forms/post, verified from the echoed form fields
  d  pagination count: quotes tagged "love" on quotes.toscrape.com = 14 across 2 pages
  e  file output: planets.csv with 4 rows, fetched through GET /tasks/{id}/files/{path}
The five tasks of one model run concurrently; wall time is server finished_at - created_at.
Run: python -m scripts.tasks.t03_model_comparison [models...] [--tasks a,b,...] [--tag repeat1]
"""
import csv
import io
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

from scripts.common import budget, tasks
from scripts.common.client import ROOT, note, save_result

T = "t03_model_comparison"
MODELS = ["moss-fast", "moss-balanced", "moss-advanced"]
LIMITS = {"max_cost_usd": 0.20, "max_runtime_seconds": 300}

FORM = {"custname": "Moss Tester", "custtel": "555-0100", "custemail": "tester@example.com",
        "size": "medium", "topping": ["bacon", "onion"], "delivery": "19:30", "comments": "Ring twice"}

TASKS = {
    "a": {"name": "Wikipedia fact lookup", "start_url": "https://en.wikipedia.org/wiki/Bemidji,_Minnesota",
          "goal": "Using the English Wikipedia article for Bemidji, Minnesota, find the city's population "
                  "in the 2020 census. Answer with just the number."},
    "b": {"name": "Two-step GitHub lookup", "start_url": "https://github.com/psf/requests",
          "goal": "Find the latest release of the GitHub repository psf/requests and the date it was "
                  "published. Answer in the form: <release tag>, <YYYY-MM-DD>."},
    "c": {"name": "Form fill", "start_url": "https://httpbin.org/forms/post",
          "goal": "Fill in and submit this pizza order form with: Customer name 'Moss Tester', Telephone "
                  "'555-0100', E-mail address 'tester@example.com', Pizza Size 'Medium', Toppings 'Bacon' and "
                  "'Onion', Preferred delivery time '19:30', Delivery instructions 'Ring twice'. After "
                  "submitting, report the 'form' object from the JSON the server returns."},
    "d": {"name": "Paginated count", "start_url": "https://quotes.toscrape.com/tag/love/",
          "goal": "Count how many quotes on this site are tagged 'love'. The tag listing may span several "
                  "pages; count across all of them. Answer with just the number."},
    "e": {"name": "Write CSV file", "start_url": None,
          "goal": "Create a CSV file named planets.csv with the header row 'name,order_from_sun' and one row "
                  "for each of the first four planets from the Sun (Mercury 1, Venus 2, Earth 3, Mars 4). "
                  "Save it as an output file of this task, then reply 'done'."},
}


def grade(key, task, csv_text=None):
    out = ((task or {}).get("result") or {}).get("output_text") or ""
    if (task or {}).get("status") != "completed":
        return False, f"status {task.get('status') if task else None}"
    if key == "a":
        ok = "14,574" in out or "14574" in out
        return ok, "expects 14,574"
    if key == "b":
        ok = "2.34.2" in out and "2026-05-14" in out
        return ok, "expects v2.34.2, 2026-05-14"
    if key == "c":
        low = out.lower()
        missing = [k for k, v in FORM.items()
                   if not all(x.lower() in low for x in (v if isinstance(v, list) else [v]))]
        return not missing, f"missing in echoed form: {missing}" if missing else "all 7 fields echoed"
    if key == "d":
        nums = re.findall(r"\b\d+\b", out)
        ok = nums[:1] == ["14"] or out.strip().rstrip(".") == "14"
        return ok, f"expects 14, first number in answer: {nums[:1]}"
    if key == "e":
        if not csv_text:
            return False, "no planets.csv in task files"
        rows = list(csv.reader(io.StringIO(csv_text.strip())))
        want = [["name", "order_from_sun"], ["Mercury", "1"], ["Venus", "2"], ["Earth", "3"], ["Mars", "4"]]
        norm = [[c.strip() for c in r] for r in rows if r]
        return norm == want, f"csv rows: {norm}"
    return False, "?"


def secs(task, a, b):
    try:
        return round((datetime.fromisoformat(task[b]) - datetime.fromisoformat(task[a])).total_seconds(), 1)
    except Exception:
        return None


def run_one(model, key, tag):
    spec = TASKS[key]
    b = tasks.body(spec["goal"], start_url=spec["start_url"], model=model, limits=LIMITS,
                   metadata={"test": T, "task": key, "tag": tag})
    code, js, r = tasks.create(T, b)
    if code != 202:
        return {"model": model, "task": key, "create_status": code, "create_body": js, "ok": False}
    task, timeline = tasks.poll(T, js["id"], interval=3, timeout=600)
    csv_text, file_list = None, None
    if key == "e" and task and task.get("status") in ("completed", "failed"):
        fc, fl = tasks.files(T, task["id"])
        file_list = fl
        for f in (fl or {}).get("data", []):
            if f["path"].lower().endswith(".csv"):
                resp = tasks.file_content(T, task["id"], f["path"])
                csv_text = resp.text if resp is not None and resp.status_code == 200 else None
                break
    cost = tasks.record(T, task, f"{model} {key} {tag}")
    ok, why = grade(key, task, csv_text)
    row = {"model": model, "task": key, "task_name": spec["name"], "tag": tag, "id": task.get("id"),
           "status": task.get("status"), "error": task.get("error"), "correct": ok, "grade_note": why,
           "wall_s": secs(task, "created_at", "finished_at"), "run_s": secs(task, "started_at", "finished_at"),
           "queue_s": secs(task, "created_at", "started_at"), "cost": (task.get("usage") or {}).get("cost"),
           "total_usd": cost, "steps": (task.get("usage") or {}).get("steps"),
           "output_text": ((task.get("result") or {}).get("output_text") or "")[:800],
           "files": file_list, "csv_text": csv_text, "timeline": timeline}
    note(T, row=row)
    print(f"{model:14} {key} {'OK  ' if ok else 'FAIL'} {task.get('status'):10} {row['wall_s']}s ${cost:.4f}  {why[:70]}"
          f" | {row['output_text'][:90]!r}")
    return row


def main():
    args = sys.argv[1:]
    tag = "run1"
    keys = list(TASKS)
    if "--tag" in args:
        i = args.index("--tag"); tag = args[i + 1]; del args[i:i + 2]
    if "--tasks" in args:
        i = args.index("--tasks"); keys = args[i + 1].split(","); del args[i:i + 2]
    models = args or MODELS
    path = ROOT / "results/raw" / f"{T}.json"
    prev = json.loads(path.read_text()) if path.exists() else {"rows": []}
    for m in models:
        budget.check("tasks", need=0.20 * len(keys))
        with ThreadPoolExecutor(max_workers=len(keys)) as ex:
            rows = list(ex.map(lambda k: run_one(m, k, tag), keys))
        prev["rows"].extend(rows)
        save_result(T, prev)
        print(budget.summary())


if __name__ == "__main__":
    main()
