# Moss Inference: hands-on evaluation

A real test of the [Moss Inference](https://docs.moss.dev/docs/inference/overview.md) Inference API and Tasks API,
run on 2026-11-26 with my own project and the $10 sign-up credit. Every request is logged (credentials redacted)
so each claim can be checked.

**One-pager:** [link to be added]

## Headline results

| | |
|---|---|
| Inference requests / spend | 439 requests, $0.09 |
| Browser tasks / spend | 68 tasks, $1.46 |
| fastlane time to first token (client-measured, incl. network) | median 189 ms, p95 554 ms (n=30); 173 ms with an index; 93 ms under steady 2 req/s load |
| Docs snippets run verbatim | 30 of 32 work; Quickstart `create_index` fails (index creation blocked by a usage limit) |
| Models on the Moss key | 19 of 19 answered, 0 `model_not_enabled` |
| Grounded answers on not-in-index questions | 0 of 3 invented |
| Task models (T-03, correctness checked) | moss-fast 10/10, median $0.006 · moss-balanced 5/5, $0.056 · moss-advanced 5/5, $0.060 |
| $0.01 cost cap | billed $0.0243 (2.4×) |
| 21 queued tasks | no 429; all 21 ran at once |
| Hidden prompt injection (own test page) | ignored; 8/8 robustness cases correct |

Details: [`FINDINGS.md`](FINDINGS.md) · paste-ready tables: [`results/summary.md`](results/summary.md) ·
one-pager blanks: [`results/onepager_values.md`](results/onepager_values.md).

## Setup

```bash
uv venv .venv && uv pip install --python .venv/bin/python -r requirements.txt   # or: python -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env    # fill in MOSS_PROJECT_ID and MOSS_PROJECT_KEY (portal → API Keys)
# JS doc snippets only:
(cd docs_snippets/js && npm install)
```

Every paid call goes through `scripts/common/budget.py`, which refuses new calls past $1.50 (inference),
$5.50 (tasks) or $7.50 total. Tasks are capped at $0.25 / 300 s by default (`scripts/common/tasks.py`).

## Run each test (from the repo root)

| Test | Command |
|---|---|
| Extract doc snippets | `.venv/bin/python -m scripts.inference.extract_snippets` |
| I-14 docs verbatim (inference) | `.venv/bin/python -m scripts.inference.i14_docs_verbatim` |
| I-14 docs verbatim (Tasks page) | `.venv/bin/python -m scripts.tasks.i14_tasks_snippets` |
| I-01 hello world | `.venv/bin/python -m scripts.inference.i01_hello` |
| I-02 three clients | `.venv/bin/python -m scripts.inference.i02_three_clients` |
| I-04 time to first token | `.venv/bin/python -m scripts.inference.i04_ttft` |
| I-05 grounding | `.venv/bin/python -m scripts.inference.i05_grounding` |
| I-06 reply cache / staleness / index propagation | `.venv/bin/python -m scripts.inference.i06_reply_cache`, `...i06b_staleness`, `...i06c_index_propagation` |
| I-07 prefix cache | `.venv/bin/python -m scripts.inference.i07_prefix_cache` |
| I-08 model matrix | `.venv/bin/python -m scripts.inference.i08_model_matrix` |
| I-09 unsupported params | `.venv/bin/python -m scripts.inference.i09_unsupported_params` |
| I-10 tools (function, moss_search, MCP) | `.venv/bin/python -m scripts.inference.i10_tools` |
| I-11 break it (+ follow-ups) | `.venv/bin/python -m scripts.inference.i11_break_it`, `...i11b_retries` |
| I-12 early stop, I-13 steady load | `.venv/bin/python -m scripts.inference.i12_i13_p2` |
| T-00/T-01 access + happy path | `.venv/bin/python -m scripts.tasks.t01_happy_path` |
| T-02 structured output | `.venv/bin/python -m scripts.tasks.t02_structured_output` |
| T-03 model comparison | `.venv/bin/python -m scripts.tasks.t03_model_comparison` |
| T-04 limits | `.venv/bin/python -m scripts.tasks.t04_limits` |
| T-05 cancel | `.venv/bin/python -m scripts.tasks.t05_cancel` |
| T-06 queue limit | `.venv/bin/python -m scripts.tasks.t06_queue_limit` |
| T-07 validation | `.venv/bin/python -m scripts.tasks.t07_validation` |
| T-08 idempotency, T-09 files | `.venv/bin/python -m scripts.tasks.t08_t09_idempotency_files` |
| T-10 robustness (needs `site/` on GitHub Pages) | `SITE=https://<user>.github.io/<repo>/site .venv/bin/python -m scripts.tasks.t10_robustness` |
| T-11 BYOK, T-12 variance, T-13 observability, default runtime | `.venv/bin/python -m scripts.tasks.t11_t12_t13_p2` |
| Rebuild `results/summary.md` | `.venv/bin/python -m scripts.report` |
| Spend so far | `.venv/bin/python -m scripts.common.budget` |

## Layout

```
scripts/common/   client.py (raw httpx + redacting JSONL logger), budget.py (ledger + limits), prices.py, tasks.py
scripts/inference/  one script per I-test     scripts/tasks/  one script per T-test
docs_snapshot/    the docs pages as read on 2026-11-26     docs_snippets/  every code block, extracted byte for byte
site/             static test pages for T-10 (prompt injection, cookie banner + modal, slow load, login wall, ...)
logs/             one JSONL line per request (redacted), ledger.jsonl     results/  summary.md, onepager_values.md, CSVs, raw/
```

Each log line has the timestamp, test id, method, URL, redacted request headers, request body (≤10 KB), status,
response headers (including `X-Moss-Request-Id`), response body (≤10 KB) and client latency.

## Scope and conduct

Only my own project and credentials. No internal or private addresses, no other projects' data, and no load
beyond one 12-request burst and a 60-second run at the documented sustained rate. Browser tasks ran only against
my own `site/` pages, Wikipedia, GitHub, and sites built for automation practice (httpbin.org, quotes.toscrape.com).
