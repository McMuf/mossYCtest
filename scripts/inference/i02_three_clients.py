"""I-02 Three clients, same call (+ two popular OpenAI-compatible wrappers).

Same instructions/input on: raw httpx, OpenAI SDK (Responses + Chat Completions),
Moss SDK (async + sync), LiteLLM, LangChain ChatOpenAI. Reply cache off so every
client reaches the model. Records lines of setup code, success, latency, and what broke.
Run: python -m scripts.inference.i02_three_clients
"""
import asyncio
import json
import time
import traceback

from scripts.common import budget
from scripts.common.client import (BASE, PROJECT_ID, PROJECT_KEY, call, instrument_httpx, note, rid,
                                   save_result)

T = "i02_three_clients"
INSTR = "You are the support agent for Acme. Answer in one sentence."
Q = "Do you ship to Canada?"
KEY = f"{PROJECT_ID}:{PROJECT_KEY}"
instrument_httpx(lambda: T)
results = []


def run(name, fn, setup_lines):
    budget.check("inference")
    t0 = time.perf_counter()
    try:
        text, usage, model, extra = fn()
        ok, err = bool(text), None
    except Exception as e:
        text, usage, model, extra = None, None, None, {}
        ok, err = False, f"{type(e).__name__}: {e}"[:600]
        traceback.print_exc()
    ms = (time.perf_counter() - t0) * 1000
    if usage:
        budget.record_inference(T, model or "moss/fastlane-1", usage, note=name)
    r = {"client": name, "ok": ok, "ms": round(ms, 1), "text": (text or "")[:200], "error": err,
         "setup_lines": setup_lines, **(extra or {})}
    results.append(r)
    note(T, client_result=r)
    print(f"{'OK  ' if ok else 'FAIL'} {name:34} {ms:7.1f} ms  {err or (text or '')[:80]}")


def raw_httpx():
    r, _, js = call(T, "POST", "/responses", {"model": "moss/fastlane-1", "instructions": INSTR, "input": Q},
                    headers={"Authorization": f"Bearer {KEY}", "Content-Type": "application/json",
                             "X-Moss-Cache": "off"})
    text = "".join(c.get("text", "") for o in js.get("output", []) for c in o.get("content", []) or [])
    return text, js.get("usage"), js.get("model"), {"request_id": rid(r)}


def openai_responses():
    from openai import OpenAI
    c = OpenAI(base_url=BASE, api_key=KEY, default_headers={"X-Moss-Cache": "off"})
    resp = c.responses.create(model="moss/fastlane-1", instructions=INSTR, input=Q)
    return resp.output_text, resp.usage.model_dump(), resp.model, {}


def openai_chat():
    from openai import OpenAI
    c = OpenAI(base_url=BASE, api_key=KEY, default_headers={"X-Moss-Cache": "off"})
    cc = c.chat.completions.create(model="moss/fastlane-1",
                                   messages=[{"role": "system", "content": INSTR}, {"role": "user", "content": Q}])
    return cc.choices[0].message.content, cc.usage.model_dump(), cc.model, {}


def moss_async():
    from moss import MossInference

    async def go():
        c = MossInference(PROJECT_ID, PROJECT_KEY)
        r = await c.responses.create(instructions=INSTR, input=Q, cache=False)
        await c.close()
        return r
    r = asyncio.run(go())
    u = r.usage
    usage = {"input_tokens": u.input_tokens, "output_tokens": u.output_tokens,
             "input_tokens_details": {"cached_tokens": getattr(u.input_tokens_details, "cached_tokens", 0)}}
    return r.output_text, usage, r.model, {"request_id": r.request_id}


def moss_sync():
    """MossInferenceSync exists but only exposes .tasks; Responses is async-only in the Python SDK."""
    from moss.inference import MossInferenceSync
    c = MossInferenceSync(PROJECT_ID, PROJECT_KEY)
    attrs = [a for a in dir(c) if not a.startswith("_")]
    c.close()
    if not hasattr(c, "responses"):
        raise AttributeError(f"MossInferenceSync has no .responses (public attrs: {attrs}); "
                             "the Python Responses API is async-only")
    return None, None, None, {}


def litellm_openai_prefix():
    import litellm
    r = litellm.completion(model="openai/moss/fastlane-1", api_base=BASE, api_key=KEY,
                           messages=[{"role": "system", "content": INSTR}, {"role": "user", "content": Q}],
                           extra_headers={"X-Moss-Cache": "off"})
    return r.choices[0].message.content, r.usage.model_dump(), "moss/fastlane-1", {"model_reported": r.model}


def langchain_chatopenai():
    from langchain_openai import ChatOpenAI
    llm = ChatOpenAI(model="moss/fastlane-1", base_url=BASE, api_key=KEY,
                     default_headers={"X-Moss-Cache": "off"})
    m = llm.invoke([("system", INSTR), ("user", Q)])
    u = m.usage_metadata or {}
    return m.content, {"input_tokens": u.get("input_tokens", 0), "output_tokens": u.get("output_tokens", 0)}, \
        "moss/fastlane-1", {}


def langchain_responses_api():
    from langchain_openai import ChatOpenAI
    llm = ChatOpenAI(model="moss/fastlane-1", base_url=BASE, api_key=KEY, use_responses_api=True,
                     default_headers={"X-Moss-Cache": "off"})
    m = llm.invoke([("system", INSTR), ("user", Q)])
    u = m.usage_metadata or {}
    text = m.text if isinstance(m.text, str) else m.text()
    return text, {"input_tokens": u.get("input_tokens", 0), "output_tokens": u.get("output_tokens", 0)}, \
        "moss/fastlane-1", {}


run("raw httpx /responses", raw_httpx, 6)
run("OpenAI SDK responses.create", openai_responses, 3)
run("OpenAI SDK chat.completions.create", openai_chat, 3)
run("Moss SDK MossInference (async)", moss_async, 4)
run("Moss SDK MossInferenceSync", moss_sync, 3)
run("LiteLLM completion(openai/...)", litellm_openai_prefix, 2)
run("LangChain ChatOpenAI (chat)", langchain_chatopenai, 3)
run("LangChain ChatOpenAI (responses)", langchain_responses_api, 3)

save_result(T, {"results": results})
print(budget.summary())
