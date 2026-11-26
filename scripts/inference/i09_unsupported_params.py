"""I-09 Unsupported parameters. Each should return 400 unsupported_parameter with the field named in
the message (docs/inference/openai-compatibility.md, models.md). `store: true` should be ignored (200).
Run: python -m scripts.inference.i09_unsupported_params
"""
import json

from scripts.common import budget
from scripts.common.client import call, default_headers, note, rid, save_result

T = "i09_unsupported_params"
R = "/responses"
C = "/chat/completions"
base_r = {"model": "moss/fastlane-1", "input": "Say OK.", "max_output_tokens": 16}
msgs = [{"role": "user", "content": "Say OK."}]
CASES = [
    # (label, path, body, field expected in message, expect)
    ("previous_response_id", R, dict(base_r, previous_response_id="resp_123"), "previous_response_id", 400),
    ("conversation", R, dict(base_r, conversation="conv_123"), "conversation", 400),
    ("store: true (docs: ignored)", R, dict(base_r, store=True), None, 200),
    ("web_search tool", R, dict(base_r, tools=[{"type": "web_search"}]), "web_search", 400),
    ("code_interpreter tool", R, dict(base_r, tools=[{"type": "code_interpreter", "container": {"type": "auto"}}]), "code_interpreter", 400),
    ("background: true", R, dict(base_r, background=True), "background", 400),
    ("include non-empty", R, dict(base_r, include=["reasoning.encrypted_content"]), "include", 400),
    ("truncation: auto", R, dict(base_r, truncation="auto"), "truncation", 400),
    ("max_tool_calls", R, dict(base_r, max_tool_calls=3), "max_tool_calls", 400),
    ("temperature on Anthropic (Responses)", R, dict(base_r, model="anthropic/claude-haiku-5.5", temperature=0.2), "temperature", 400),
    ("temperature=1 on Anthropic (counts as unset)", R, dict(base_r, model="anthropic/claude-haiku-5.5", temperature=1), None, 200),
    ("top_p on Anthropic (Chat)", C, {"model": "anthropic/claude-haiku-5.5", "messages": msgs, "top_p": 0.5, "max_tokens": 16}, "top_p", 400),
    ("stop on OpenAI model (Chat)", C, {"model": "openai/gpt-6-luna", "messages": msgs, "stop": ["\n"], "max_tokens": 64}, "stop", 400),
    ("seed on Google (Chat)", C, {"model": "google/gemini-3.5-flash-lite", "messages": msgs, "seed": 7, "max_tokens": 16}, "seed", 400),
    ("json_object on Anthropic (Chat)", C, {"model": "anthropic/claude-haiku-5.5", "messages": msgs,
                                           "response_format": {"type": "json_object"}, "max_tokens": 16}, "response_format", 400),
    ("json_schema on Anthropic, no additionalProperties (vendor rule)", C, {"model": "anthropic/claude-haiku-5.5", "messages":
        [{"role": "user", "content": "Return {\"ok\": true}"}], "max_tokens": 32, "response_format": {"type": "json_schema",
        "json_schema": {"name": "r", "schema": {"type": "object", "properties": {"ok": {"type": "boolean"}}, "required": ["ok"]}}}}, None, 200),
    ("json_schema on Anthropic, additionalProperties:false", C, {"model": "anthropic/claude-haiku-5.5", "messages":
        [{"role": "user", "content": "Return {\"ok\": true}"}], "max_tokens": 32, "response_format": {"type": "json_schema",
        "json_schema": {"name": "r", "schema": {"type": "object", "properties": {"ok": {"type": "boolean"}}, "required": ["ok"],
        "additionalProperties": False}}}}, None, 200),
    ("logprobs on fastlane (Chat)", C, {"model": "moss/fastlane-1", "messages": msgs, "logprobs": True, "max_tokens": 16}, None, 200),
    ("stop on open model (docs: none refused)", C, {"model": "deepseek/deepseek-v4.1-flash", "messages": msgs, "stop": ["\n"], "max_tokens": 16}, None, 200),
]


def main():
    rows = []
    for label, path, body, field, expect in CASES:
        budget.check("inference")
        r, lat, js = call(T, "POST", path, body, headers=default_headers({"X-Moss-Cache": "off"}), extra_log={"case": label})
        js = js or {}
        err = js.get("error") or {}
        if r.status_code == 200:
            budget.record_inference(T, body["model"], js.get("usage"), request_id=rid(r), note=label)
        msg = err.get("message") or ""
        names_field = (field.lower() in msg.lower()) if field else None
        if label.startswith("logprobs") and r.status_code == 200:
            label += " -> silently ignored" if not any(c.get("logprobs") for c in js.get("choices", [])) else " -> returned"
        verdict = ("CONFIRMED" if (expect is None or r.status_code == expect) and
                   (field is None or (err.get("code") == "unsupported_parameter" and names_field)) else "DISCREPANCY")
        row = {"case": label, "path": path, "expected_http": expect, "http": r.status_code, "type": err.get("type"),
               "code": err.get("code"), "message": msg, "names_field": names_field,
               "has_message_type_code": all(k in err for k in ("message", "type", "code")) if err else None,
               "verdict": verdict, "request_id": rid(r)}
        rows.append(row)
        print(f"{verdict:11} {label:46} {r.status_code} {err.get('code') or '':22} {msg[:90]}")
    note(T, rows=rows)
    save_result(T, {"rows": rows})
    print(budget.summary())


if __name__ == "__main__":
    main()
