"""T-08 Idempotency + T-09 Files.
T-08: same Idempotency-Key + same body twice -> same task id, Idempotent-Replayed: true, one bill.
      same key + different body -> 422 idempotency_key_reused.
T-09: list files while the task is running (expect 409 task_not_finished), then after it ends; fetch a
      screenshot and the session video named by the undocumented /trace route; try path traversal
      (../x, %2e%2e/, absolute) and a missing file on our own task.
Run: python -m scripts.tasks.t08_t09_idempotency_files
"""
import json
import uuid

from scripts.common import tasks
from scripts.common.client import ROOT, call, note, save_result

T8, T9 = "t08_idempotency", "t09_files"
GOAL = "Open https://en.wikipedia.org/wiki/Sphagnum and tell me the first sentence of the article."


def main():
    key = f"moss-eval-{uuid.uuid4()}"
    b = tasks.body(GOAL, model="moss-fast", limits={"max_cost_usd": 0.05, "max_runtime_seconds": 120})
    c1, j1, r1 = tasks.create(T8, b, headers={"Idempotency-Key": key})
    c2, j2, r2 = tasks.create(T8, b, headers={"Idempotency-Key": key})
    b_diff = dict(b, goal=GOAL.replace("first", "second"))
    c3, j3, r3 = tasks.create(T8, b_diff, headers={"Idempotency-Key": key})
    tid = j1["id"]

    # T-09 while running
    fc_run, fl_run = tasks.files(T9, tid)
    r_file_run = tasks.file_content(T9, tid, "screenshots/x.png")
    r_trace_run, _, tr_run = call(T9, "GET", f"/tasks/{tid}/trace")

    task, _ = tasks.poll(T8, tid, interval=2)
    tasks.record(T8, task, "idempotency (billed once?)")
    t8 = {"key_reuse_same_body": {"http1": c1, "http2": c2, "same_id": j1.get("id") == (j2 or {}).get("id"),
                                  "replayed_header": r2.headers.get("idempotent-replayed")},
          "key_reuse_other_body": {"http": c3, "code": ((j3 or {}).get("error") or {}).get("code"),
                                   "message": ((j3 or {}).get("error") or {}).get("message")},
          "task_cost": ((task.get("usage") or {}).get("cost") or {})}
    note(T8, result=t8)
    save_result(T8, t8)
    print("T-08", json.dumps(t8, indent=1))

    # T-09 after finish
    fc, fl = tasks.files(T9, tid)
    paths = [f["path"] for f in (fl or {}).get("data", [])]
    shot = next((p for p in paths if p.endswith(".png")), None)
    shot_r = tasks.file_content(T9, tid, shot) if shot else None
    if shot_r is not None and shot_r.status_code == 200:
        (ROOT / "results" / "t09_sample_screenshot.png").write_bytes(shot_r.content)
    rt, _, trace = call(T9, "GET", f"/tasks/{tid}/trace")
    video = ((trace or {}).get("video") or {}).get("path")
    vid_r = tasks.file_content(T9, tid, video) if video else None
    probes = {}
    for p in ["../x", "..%2F..%2Fetc%2Fpasswd", "%2e%2e/%2e%2e/x", "/etc/passwd", "screenshots/../../x", "does-not-exist.txt"]:
        r = tasks.file_content(T9, tid, p)
        probes[p] = {"http": r.status_code if r is not None else None, "body": (r.text[:200] if r is not None else None)}
    t9 = {"task_id": tid, "while_running": {"files_http": fc_run, "files_body": fl_run,
                                            "file_http": r_file_run.status_code if r_file_run is not None else None,
                                            "trace_http": r_trace_run.status_code, "trace_body": tr_run},
          "after_finish": {"files_http": fc, "paths": paths, "screenshot": shot,
                           "screenshot_http": shot_r.status_code if shot_r is not None else None,
                           "screenshot_type": shot_r.headers.get("content-type") if shot_r is not None else None,
                           "trace_http": rt.status_code, "trace_keys": sorted((trace or {}).keys()),
                           "video_path_from_trace": video, "video_in_file_list": video in paths if video else None,
                           "video_http": vid_r.status_code if vid_r is not None else None,
                           "video_type": vid_r.headers.get("content-type") if vid_r is not None else None,
                           "video_bytes": len(vid_r.content) if vid_r is not None and vid_r.status_code == 200 else None},
          "traversal_probes": probes}
    note(T9, result=t9)
    save_result(T9, t9)
    print("T-09", json.dumps(t9, indent=1)[:5000])


if __name__ == "__main__":
    main()
