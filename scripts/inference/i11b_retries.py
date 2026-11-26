"""I-11b Follow-ups to I-11:
- 'Bearer <project_key>' alone (the key the portal shows) got a connection reset instead of 401: retry 5x
  with httpx and 3x with curl to see if it is consistent.
- 'Bearer ' (empty) could not be sent by httpx (client rejects trailing space): send it with curl.
- 33 indexes got 403 (nonexistent names checked first). Retry with 33 copies of real index names,
  so only the count rule applies (docs: more than 32 returns 400).
Run: python -m scripts.inference.i11b_retries
"""
import json
import subprocess
import time

import httpx

from scripts.common.client import BASE, PROJECT_KEY, call, default_headers, log, note, save_result

T = "i11_break_it"
TINY = {"model": "moss/fastlane-1", "input": "Say OK.", "max_output_tokens": 16}


def curl(label, auth_header):
    args = ["curl", "-s", "-m", "30", "-o", "-", "-w", "\n%{http_code}", f"{BASE}/responses",
            "-H", "Content-Type: application/json", "-d", json.dumps(TINY)]
    if auth_header is not None:
        args += ["-H", auth_header]
    p = subprocess.run(args, capture_output=True, text=True)
    body, _, code = p.stdout.rpartition("\n")
    log(T, {"kind": "request", "via": "curl", "case": label, "method": "POST", "url": f"{BASE}/responses",
            "request_headers": {"Authorization": "<REDACTED>"}, "status": int(code) if code.isdigit() else None,
            "response_body": body[:2000], "curl_exit": p.returncode, "curl_stderr": p.stderr[:300]})
    return {"case": label, "via": "curl", "http": code, "exit": p.returncode, "body": body[:300]}


def main():
    rows = []
    for i in range(5):
        r, lat, js = call(T, "POST", "/responses", TINY, headers={"Content-Type": "application/json",
                                                                  "Authorization": f"Bearer {PROJECT_KEY}"},
                          extra_log={"case": f"auth: key only, httpx retry {i + 1}"}, client=httpx.Client(timeout=30))
        rows.append({"case": "key only", "via": "httpx", "try": i + 1, "http": r.status_code if r is not None else None,
                     "body": (js or {}).get("error") if r is not None else "connection error (see log)"})
        time.sleep(1)
    for i in range(3):
        rows.append(dict(curl("auth: key only, curl", f"Authorization: Bearer {PROJECT_KEY}"), attempt=i + 1))
    rows.append(curl("auth: 'Bearer ' empty, curl", "Authorization: Bearer "))
    names = ["faq", "larkspur-faq", "product-search-context"] * 11
    r, lat, js = call(T, "POST", "/responses", TINY,
                      headers=default_headers({"X-Moss-Indexes": ",".join(names), "X-Moss-Cache": "off"}),
                      extra_log={"case": "33 index names (real names, repeated)"})
    rows.append({"case": "33 real index names", "http": r.status_code, "body": (js or {}).get("error")})
    for x in rows:
        print(x)
    note(T, followups=rows)
    save_result("i11b_retries", {"rows": rows})


if __name__ == "__main__":
    main()
