"""Raw httpx client for Moss Inference with a redacting JSONL logger.

Every request writes one line to logs/<test_id>.jsonl. The Authorization header,
the project id and the project key are redacted everywhere before writing.
"""
import asyncio
import json
import os
import time
from pathlib import Path

import httpx
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
LOGS = ROOT / "logs"
load_dotenv(ROOT / ".env")

BASE = "https://inference.moss.dev/v1"
PROJECT_ID = os.environ.get("MOSS_PROJECT_ID", "")
PROJECT_KEY = os.environ.get("MOSS_PROJECT_KEY", "")
TRUNC = 10 * 1024


def auth_value() -> str:
    return f"Bearer {PROJECT_ID}:{PROJECT_KEY}"


def default_headers(extra: dict | None = None) -> dict:
    h = {"Authorization": auth_value(), "Content-Type": "application/json"}
    h.update(extra or {})
    return h


def _redact_str(s: str) -> str:
    if PROJECT_KEY:
        s = s.replace(PROJECT_KEY, "<PROJECT_KEY>")
    if PROJECT_ID:
        s = s.replace(PROJECT_ID, "<PROJECT_ID>")
    return s


def redact(obj):
    if isinstance(obj, str):
        return _redact_str(obj)
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if isinstance(k, str) and k.lower() in ("authorization", "x-moss-provider-key"):
                out[k] = "<REDACTED>" if v else v
            else:
                out[k] = redact(v)
        return out
    if isinstance(obj, (list, tuple)):
        return [redact(v) for v in obj]
    return obj


def _trunc(s):
    if s is None:
        return None
    if isinstance(s, bytes):
        try:
            s = s.decode("utf-8")
        except UnicodeDecodeError:
            return f"<{len(s)} binary bytes>"
    if len(s) > TRUNC:
        return s[:TRUNC] + f"...<truncated, {len(s)} chars total>"
    return s


def _body_for_log(body):
    if body is None:
        return None
    if isinstance(body, (dict, list)):
        body = json.dumps(body)
    s = _trunc(body)
    try:
        return json.loads(s)
    except Exception:
        return s


def log(test_id: str, record: dict) -> None:
    LOGS.mkdir(exist_ok=True)
    rec = {"ts": time.time(), "iso": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "test_id": test_id}
    rec.update(record)
    with (LOGS / f"{test_id}.jsonl").open("a") as f:
        f.write(json.dumps(redact(rec), default=str) + "\n")


def note(test_id: str, **fields) -> None:
    """A non-request record (a verdict, an observation). `kind: note` keeps it out of request counts."""
    log(test_id, {"kind": "note", **fields})


def _record(method, url, req_headers, req_body, resp: httpx.Response | None, latency_ms, extra=None,
            resp_body=None, error=None):
    rec = {"kind": "request", "method": method, "url": str(url),
           "request_headers": dict(req_headers or {}), "request_body": _body_for_log(req_body),
           "status": resp.status_code if resp is not None else None,
           "response_headers": dict(resp.headers) if resp is not None else None,
           "response_body": _body_for_log(resp_body if resp_body is not None else
                                          (resp.content if resp is not None else None)),
           "latency_ms": round(latency_ms, 2) if latency_ms is not None else None}
    if error:
        rec["error"] = error
    if extra:
        rec.update(extra)
    return rec


def call(test_id: str, method: str, path: str, json_body=None, content=None, headers=None,
         timeout: float = 120, extra_log: dict | None = None, client: httpx.Client | None = None):
    """Send one request. Returns (response or None, latency_ms, parsed json or None)."""
    url = path if path.startswith("http") else BASE + path
    hdrs = default_headers() if headers is None else headers
    body = content if content is not None else (json.dumps(json_body) if json_body is not None else None)
    c = client or httpx.Client(timeout=timeout)
    t0 = time.perf_counter()
    try:
        resp = c.request(method, url, headers=hdrs, content=body)
        lat = (time.perf_counter() - t0) * 1000
    except Exception as e:
        lat = (time.perf_counter() - t0) * 1000
        log(test_id, _record(method, url, hdrs, body, None, lat, extra_log, error=repr(e)))
        return None, lat, None
    finally:
        if client is None:
            pass
    log(test_id, _record(method, url, hdrs, body, resp, lat, extra_log))
    try:
        parsed = resp.json()
    except Exception:
        parsed = None
    return resp, lat, parsed


async def acall(test_id: str, client: httpx.AsyncClient, method: str, path: str, json_body=None,
                headers=None, extra_log: dict | None = None):
    url = path if path.startswith("http") else BASE + path
    hdrs = default_headers() if headers is None else headers
    body = json.dumps(json_body) if json_body is not None else None
    t0 = time.perf_counter()
    t_wall = time.time()
    try:
        resp = await client.request(method, url, headers=hdrs, content=body)
        lat = (time.perf_counter() - t0) * 1000
    except Exception as e:
        lat = (time.perf_counter() - t0) * 1000
        log(test_id, _record(method, url, hdrs, body, None, lat, {"sent_at": t_wall, **(extra_log or {})},
                             error=repr(e)))
        return None, lat, None
    log(test_id, _record(method, url, hdrs, body, resp, lat, {"sent_at": t_wall, **(extra_log or {})}))
    try:
        parsed = resp.json()
    except Exception:
        parsed = None
    return resp, lat, parsed


def stream(test_id: str, path: str, body: dict, headers: dict | None = None, timeout: float = 120,
           stop_after_chars: int | None = None, extra_log: dict | None = None,
           client: httpx.Client | None = None) -> dict:
    """POST a streaming request and time it.

    Returns dict with status, headers, ttft_ms (first text delta), first_event_ms,
    total_ms, text, final (the final Responses object or last chat chunk with usage),
    usage, error_event, n_events. Logs one record per request (body = event summary).
    """
    url = BASE + path
    hdrs = default_headers(headers)
    body = dict(body, stream=True)
    c = client or httpx.Client(timeout=timeout)
    out = {"status": None, "ttft_ms": None, "first_event_ms": None, "total_ms": None, "text": "",
           "final": None, "usage": None, "error_event": None, "n_events": 0, "event_types": {},
           "stopped_early": False, "headers": {}}
    t0 = time.perf_counter()
    raw_events = []
    try:
        with c.stream("POST", url, headers=hdrs, content=json.dumps(body)) as r:
            out["status"] = r.status_code
            out["headers"] = dict(r.headers)
            out["headers_ms"] = (time.perf_counter() - t0) * 1000
            if r.status_code != 200:
                err_body = r.read()
                out["total_ms"] = (time.perf_counter() - t0) * 1000
                out["error_body"] = _body_for_log(err_body)
                log(test_id, _record("POST", url, hdrs, body, r, out["total_ms"], extra_log, resp_body=err_body))
                return out
            for line in r.iter_lines():
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                now = (time.perf_counter() - t0) * 1000
                if data == "[DONE]":
                    raw_events.append({"t_ms": round(now, 1), "type": "[DONE]"})
                    continue
                try:
                    ev = json.loads(data)
                except Exception:
                    continue
                out["n_events"] += 1
                if out["first_event_ms"] is None:
                    out["first_event_ms"] = now
                et = ev.get("type") or ev.get("object") or "?"
                out["event_types"][et] = out["event_types"].get(et, 0) + 1
                delta = None
                if et == "response.output_text.delta":
                    delta = ev.get("delta", "")
                elif et == "chat.completion.chunk":
                    if ev.get("choices"):
                        delta = (ev["choices"][0].get("delta") or {}).get("content")
                    if ev.get("usage"):
                        out["usage"] = ev["usage"]
                        out["final"] = ev
                    if ev.get("error"):
                        out["error_event"] = ev
                if delta:
                    if out["ttft_ms"] is None:
                        out["ttft_ms"] = now
                    out["text"] += delta
                if et in ("response.completed", "response.incomplete", "response.failed"):
                    out["final"] = ev.get("response")
                    out["usage"] = (ev.get("response") or {}).get("usage")
                    if et == "response.failed":
                        out["error_event"] = ev
                if len(raw_events) < 8 or et.startswith("response.c") or et.startswith("response.f"):
                    raw_events.append({"t_ms": round(now, 1), "type": et,
                                       "data": ev if et != "response.output_text.delta" else {"delta": delta}})
                if stop_after_chars and len(out["text"]) >= stop_after_chars:
                    out["stopped_early"] = True
                    break
            out["total_ms"] = (time.perf_counter() - t0) * 1000
            log(test_id, _record("POST", url, hdrs, body, r, out["total_ms"],
                                 {"stream": True, "ttft_ms": out["ttft_ms"], "first_event_ms": out["first_event_ms"],
                                  "headers_ms": out.get("headers_ms"), "n_events": out["n_events"],
                                  "event_types": out["event_types"], "stopped_early": out["stopped_early"],
                                  **(extra_log or {})},
                                 resp_body={"events_sample": raw_events, "text": out["text"][:2000]}))
    except Exception as e:
        out["total_ms"] = (time.perf_counter() - t0) * 1000
        out["exception"] = repr(e)
        log(test_id, _record("POST", url, hdrs, body, None, out["total_ms"], extra_log, error=repr(e)))
    return out


def rid(resp_or_headers) -> str | None:
    h = resp_or_headers.headers if hasattr(resp_or_headers, "headers") else (resp_or_headers or {})
    return h.get("x-moss-request-id")


# ---- SDK instrumentation: log whatever the OpenAI / Moss SDKs send through httpx ----

_patched = {}


def instrument_httpx(test_id_getter):
    """Patch httpx send so SDK traffic is logged. `test_id_getter()` returns the current test id."""
    if _patched:
        return
    orig_sync = httpx.Client.send
    orig_async = httpx.AsyncClient.send

    def _log(request: httpx.Request, resp, lat, err=None):
        body = None
        try:
            body = request.content
        except Exception:
            pass
        rb = None
        if resp is not None:
            try:
                rb = resp.content
            except Exception:
                rb = "<streamed: body not captured>"
        log(test_id_getter(), _record(request.method, request.url, dict(request.headers), body, resp, lat,
                                      {"via": "sdk"}, resp_body=rb, error=err))

    def send(self, request, *a, **kw):
        t0 = time.perf_counter()
        try:
            r = orig_sync(self, request, *a, **kw)
        except Exception as e:
            _log(request, None, (time.perf_counter() - t0) * 1000, repr(e))
            raise
        if "event-stream" not in r.headers.get("content-type", ""):
            r.read()
        _log(request, r, (time.perf_counter() - t0) * 1000)
        return r

    async def asend(self, request, *a, **kw):
        t0 = time.perf_counter()
        try:
            r = await orig_async(self, request, *a, **kw)
        except Exception as e:
            _log(request, None, (time.perf_counter() - t0) * 1000, repr(e))
            raise
        if "event-stream" not in r.headers.get("content-type", ""):
            await r.aread()
        _log(request, r, (time.perf_counter() - t0) * 1000)
        return r

    httpx.Client.send = send
    httpx.AsyncClient.send = asend
    _patched["on"] = True


def pct(values, p):
    v = sorted(x for x in values if x is not None)
    if not v:
        return None
    k = (len(v) - 1) * p / 100
    f = int(k)
    c = min(f + 1, len(v) - 1)
    return v[f] + (v[c] - v[f]) * (k - f)


def stats(values):
    v = [x for x in values if x is not None]
    if not v:
        return {"n": 0}
    return {"n": len(v), "median": round(pct(v, 50), 1), "p95": round(pct(v, 95), 1),
            "min": round(min(v), 1), "max": round(max(v), 1)}


RESULTS = ROOT / "results"


def save_result(test_id: str, data: dict) -> None:
    """Structured result for one test, read later by scripts/report.py."""
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "raw").mkdir(exist_ok=True)
    (RESULTS / "raw" / f"{test_id}.json").write_text(json.dumps(redact(data), indent=2, default=str))
