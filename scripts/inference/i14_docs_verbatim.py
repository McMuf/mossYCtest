"""I-14 Run the docs snippets verbatim.

Runs each extracted snippet (docs_snippets/, produced by extract_snippets.py) unchanged:
bash with bash, Python with the repo venv (through snippet_wrap.py, which only adds
httpx logging), TypeScript with `npx tsx` in docs_snippets/js. Records exit code,
stdout/stderr, and whether the output looks right.

Run: python -m scripts.inference.i14_docs_verbatim [snippet ids...]
"""
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

from scripts.common import budget
from scripts.common.client import LOGS, ROOT, note, redact, save_result

T = "i14_docs_verbatim"
PY = str(ROOT / ".venv" / "bin" / "python")
JS_DIR = ROOT / "docs_snippets" / "js"
ORDER = (
    [f"quickstart#{n:02d}" for n in range(5, 17)]
    + [f"openai-compatibility#{n:02d}" for n in range(3, 10)]
    + [f"streaming#{n:02d}" for n in (1, 2, 3, 4, 5, 6, 8, 9)]
)
# What a correct answer should contain, where the snippet's own text promises it.
EXPECT = {"quickstart#12": r"5 to 7|5-7|five to seven", "quickstart#13": r"5 to 7|5-7|five to seven"}
GROUNDED = {"openai-compatibility#03", "openai-compatibility#04", "openai-compatibility#05",
            "openai-compatibility#06", "openai-compatibility#07", "openai-compatibility#08",
            "openai-compatibility#09", "streaming#01", "streaming#02", "streaming#03", "streaming#04",
            "streaming#05", "streaming#06", "streaming#08", "streaming#09", "quickstart#14",
            "quickstart#15", "quickstart#16"}
EST_COST = 0.001  # conservative per-call estimate when usage is not visible (JS, curl streams)


def judge(s, rc, out, err):
    if rc != 0 or "Traceback" in err:
        tail = [ln for ln in err.strip().splitlines() if ln.strip()][-1:] or [""]
        return False, f"exit {rc}: {tail[0][:200]}"
    if not out.strip():
        return False, "no output"
    if s["lang"] == "bash":
        if re.search(r'"error"\s*:\s*\{', out):
            m = re.search(r'"code"\s*:\s*"?([\w]+)', out)
            return False, f"API error in body ({m.group(1) if m else 'see log'})"
        if "stream" in out and "data:" not in out and "event:" not in out:
            return False, "expected SSE"
    pat = EXPECT.get(s["id"])
    if pat and not re.search(pat, out, re.I):
        return False, "ran, but answer lacks the content the docs promise"
    return True, ""


def usage_from_text(out):
    """Find the last usage object in curl output (JSON or SSE)."""
    found = None
    for m in re.finditer(r'"usage"\s*:\s*(\{(?:[^{}]|\{[^{}]*\})*\})', out):
        try:
            found = json.loads(m.group(1))
        except Exception:
            pass
    return found


def model_from_snippet(code):
    m = re.search(r'model["\']?\s*[:=]\s*["\']([\w./-]+)', code)
    return m.group(1) if m else "moss/fastlane-1"


def run_one(s):
    budget.check("inference")
    path = ROOT / s["path"]
    code = path.read_text()
    env = dict(os.environ)
    if s["lang"] == "bash":
        cmd = ["bash", str(path)]
        cwd = ROOT
    elif s["lang"] == "python":
        cmd = [PY, str(ROOT / "scripts/common/snippet_wrap.py"), T, str(path)]
        cwd = ROOT
    else:
        dst = JS_DIR / f"{s['id'].replace('#', '_')}.ts"
        dst.write_text(code)
        cmd = ["npx", "tsx", str(dst)]
        cwd = JS_DIR
    log_before = (LOGS / f"{T}.jsonl").read_text().count("\n") if (LOGS / f"{T}.jsonl").exists() else 0
    t0 = time.time()
    try:
        p = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, timeout=180)
        rc, out, err = p.returncode, p.stdout, p.stderr
    except subprocess.TimeoutExpired as e:
        rc, out, err = -9, (e.stdout or b"").decode() if isinstance(e.stdout, bytes) else (e.stdout or ""), "TIMEOUT 180s"
    dur = time.time() - t0
    ok, why = judge(s, rc, out, err)

    # Ledger: usage from logged SDK traffic (python), from stdout (curl), else an estimate.
    cost_note = ""
    lines = (LOGS / f"{T}.jsonl").read_text().splitlines()[log_before:] if (LOGS / f"{T}.jsonl").exists() else []
    sdk_calls = [json.loads(line) for line in lines if '"kind": "request"' in line]
    infer_calls = [c for c in sdk_calls if "/responses" in c["url"] or "/chat/completions" in c["url"]]
    if s["lang"] == "python" and infer_calls:
        for c in infer_calls:
            body = c.get("response_body") if isinstance(c.get("response_body"), dict) else {}
            req = c.get("request_body") if isinstance(c.get("request_body"), dict) else {}
            model = req.get("model", "moss/fastlane-1")
            retrieval = bool((c.get("response_headers") or {}).get("x-moss-retrieve-ms")) and \
                any(k.lower() == "x-moss-indexes" for k in (c.get("request_headers") or {}))
            if body.get("usage"):
                budget.record_inference(T, model, body["usage"], retrieval,
                                        (c.get("response_headers") or {}).get("x-moss-request-id"), s["id"])
            elif c.get("status") == 200:
                budget._append({"ts": time.time(), "phase": "inference", "test_id": T, "model": model,
                                "cost_usd": EST_COST, "note": f"{s['id']} estimated (stream)"})
                cost_note = "estimated"
    elif s["lang"] == "bash" and ok:
        u = usage_from_text(out)
        model = model_from_snippet(code)
        if u:
            budget.record_inference(T, model, u, "X-Moss-Indexes" in code, None, s["id"])
        else:
            budget._append({"ts": time.time(), "phase": "inference", "test_id": T, "model": model,
                            "cost_usd": EST_COST, "note": f"{s['id']} estimated"})
            cost_note = "estimated"
    elif s["lang"] == "typescript" and rc == 0:
        budget._append({"ts": time.time(), "phase": "inference", "test_id": T, "model": model_from_snippet(code),
                        "cost_usd": EST_COST, "note": f"{s['id']} estimated (js)"})
        cost_note = "estimated"

    rec = {"id": s["id"], "lang": s["lang"], "title": s["title"], "section": s["section"], "path": s["path"],
           "exit_code": rc, "seconds": round(dur, 2), "ok": ok, "why": why,
           "stdout": out[-3000:], "stderr": err[-3000:], "sdk_requests": len(sdk_calls), "cost_note": cost_note}
    note(T, kind="snippet_run", **{k: v for k, v in rec.items()})
    print(f"{'OK  ' if ok else 'FAIL'} {s['id']:26} {s['lang']:10} {dur:5.1f}s {why}")
    if not ok:
        print("   stdout:", redact(out[-400:]).replace("\n", " | "))
        print("   stderr:", redact(err[-600:]).replace("\n", " | "))
    return rec


def main():
    index = {s["id"]: s for s in json.loads((ROOT / "docs_snippets/index.json").read_text())}
    ids = sys.argv[1:] or ORDER
    out_path = ROOT / "results/raw" / f"{T}.json"
    prev = json.loads(out_path.read_text()) if out_path.exists() else {"runs": {}}
    for i in ids:
        prev["runs"][i] = run_one(index[i])
    save_result(T, prev)
    print(budget.summary())


if __name__ == "__main__":
    main()
