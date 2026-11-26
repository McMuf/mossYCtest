"""Spend ledger and phase limits.

Every paid call appends one line to logs/ledger.jsonl. `check(phase)` refuses to start
a new paid call once the running total passes the phase limit or the hard stop.
Inference costs are computed client-side from `usage` and prices.py; task costs are
the server's `usage.cost.total_usd`.
"""
import json
import time
from pathlib import Path

from .prices import RETRIEVAL_USD, token_cost

ROOT = Path(__file__).resolve().parents[2]
LEDGER = ROOT / "logs" / "ledger.jsonl"

LIMITS = {"inference": 1.50, "tasks": 5.50}
HARD_STOP = 7.50


class BudgetExceeded(RuntimeError):
    pass


def _entries():
    if not LEDGER.exists():
        return []
    return [json.loads(line) for line in LEDGER.read_text().splitlines() if line.strip()]


def total(phase: str | None = None) -> float:
    """Running total. Tasks are cumulative: for a task id only its latest entry counts."""
    seen_tasks = {}
    s = 0.0
    for e in _entries():
        if phase and e["phase"] != phase:
            continue
        if e.get("task_id"):
            seen_tasks[e["task_id"]] = e["cost_usd"]
        else:
            s += e["cost_usd"]
    return s + sum(v or 0 for v in seen_tasks.values())


def check(phase: str, need: float = 0.0) -> None:
    t_all, t_phase = total(), total(phase)
    if t_all + need >= HARD_STOP:
        raise BudgetExceeded(f"hard stop: total ${t_all:.4f} (+{need}) >= ${HARD_STOP}")
    if t_phase + need >= LIMITS[phase]:
        raise BudgetExceeded(f"{phase} limit: ${t_phase:.4f} (+{need}) >= ${LIMITS[phase]}")


def _append(entry: dict) -> None:
    LEDGER.parent.mkdir(exist_ok=True)
    with LEDGER.open("a") as f:
        f.write(json.dumps(entry) + "\n")


def usage_tokens(usage: dict | None) -> tuple[int, int, int]:
    """(input, cached, output) from a Responses or Chat Completions usage object."""
    if not usage:
        return 0, 0, 0
    inp = usage.get("input_tokens", usage.get("prompt_tokens", 0)) or 0
    out = usage.get("output_tokens", usage.get("completion_tokens", 0)) or 0
    det = usage.get("input_tokens_details") or usage.get("prompt_tokens_details") or {}
    cached = (det or {}).get("cached_tokens", 0) or 0
    return inp, cached, out


def record_inference(test_id: str, model: str, usage: dict | None, retrieval: bool = False,
                     request_id: str | None = None, note: str = "") -> float:
    inp, cached, out = usage_tokens(usage)
    cost = token_cost(model, inp, cached, out) + (RETRIEVAL_USD if retrieval else 0.0)
    _append({"ts": time.time(), "phase": "inference", "test_id": test_id, "model": model,
             "input_tokens": inp, "cached_tokens": cached, "output_tokens": out,
             "retrieval": retrieval, "cost_usd": round(cost, 8), "request_id": request_id,
             "note": note})
    return cost


def record_task(test_id: str, task: dict, note: str = "") -> float:
    cost = ((task.get("usage") or {}).get("cost") or {}).get("total_usd")
    if cost is None:
        cost = (task.get("usage") or {}).get("cost_usd") or 0.0
    _append({"ts": time.time(), "phase": "tasks", "test_id": test_id, "task_id": task.get("id"),
             "model": task.get("model"), "status": task.get("status"),
             "cost_usd": cost, "cost": (task.get("usage") or {}).get("cost"), "note": note})
    return cost


def summary() -> str:
    return (f"inference ${total('inference'):.4f} / ${LIMITS['inference']}, "
            f"tasks ${total('tasks'):.4f} / ${LIMITS['tasks']}, "
            f"all ${total():.4f} / ${HARD_STOP}")


if __name__ == "__main__":
    print(summary())
