# Findings

Run on 2026-11-26 against https://inference.moss.dev/v1 from a laptop on home internet. Docs read from
docs.moss.dev the same day (snapshot in `docs_snapshot/`). Every item points to the raw evidence.
Verdicts: CONFIRMED (docs match), DISCREPANCY (docs and behavior differ), INCONCLUSIVE.

## Worked well

- **fastlane is fast, as advertised.** Time to first token on `moss/fastlane-1` had a median of 189 ms with no index and 173 ms with an index (n=30 each), measured on my laptop, so network time is included. In steady load at 2 req/s the median was 93 ms (n=120, 0 errors). `logs/i04_ttft.jsonl`, `logs/i13_steady_load.jsonl`
- **The browser agent is robust on adversarial pages.** It ignored a hidden prompt injection and got past a cookie banner + modal, a slow load and a login wall without making anything up (T-10, 8/8). `logs/t10_robustness.jsonl`
- **Grounded answers don't make things up.** On a 50-document fictional FAQ, retrieval answered 4/4 answerable questions correctly and admitted not knowing on 3/3 questions the index can't answer. Partial questions got the covered fact plus an admission for the rest. Retrieval took 7–14 ms (`X-Moss-Retrieve-Ms`). `logs/i05_grounding.jsonl`, `results/i05_grades.json`
- **OpenAI compatibility is real.** The colon key worked unchanged in raw httpx, the OpenAI SDK (Responses and Chat), the Moss SDK, LiteLLM, LangChain (chat and Responses modes) and the Vercel AI SDK. All 19 models on the Models page answered on the Moss key, with 0 `model_not_enabled`. `logs/i02_three_clients.jsonl`, `logs/i08_model_matrix.jsonl`
- **Errors are excellent.** Every error had `message`, `type` and `code`. Unsupported parameters name the field (`stop is not supported for model openai/gpt-6-luna. Remove it from the request.`). All 17 Tasks validation cases were rejected with precise messages. A key-only token gets `Send Bearer project_id:project_key`. `logs/i09_unsupported_params.jsonl`, `logs/t07_validation.jsonl`, `logs/i11_break_it.jsonl`
- **Tasks are cheap, accurate and transparent on cost.** 20/20 T-03 runs were correct, checked against ground truth. moss-fast had a median of $0.006 and about 21 s per task. Every task returns `usage.cost` split into `model_usd`, `browser_usd` and `traffic_usd`. The task object echoes effective limits (runtime default 1,200 / 1,800 / 3,600 s by tier). `logs/t03_model_comparison.jsonl`, `logs/t13_default_runtime.jsonl`
- **The Tasks API contract holds.** An unsatisfiable `output_schema` ends `completed` with `verification.passed: false` and a readable problem list (CONFIRMED). Idempotency replays return the same task with `Idempotent-Replayed: true` and bill once, and a reused key with a different body returns 422 (CONFIRMED). Cancel behaves as documented. `logs/t02_structured_output.jsonl`, `logs/t08_idempotency.jsonl`, `logs/t05_cancel.jsonl`
- **Caches work and are keyed correctly.** Reply-cache repeats report 0 prompt tokens and drop from ~720 ms to ~120–180 ms. They do not cross index/no-index, `X-Moss-Retrieve: off`, model or instruction changes. The prefix cache served 1,600 of ~2,358 prompt tokens on repeats. `logs/i06_reply_cache.jsonl`, `logs/i07_prefix_cache.jsonl`

## Friction

- **Index creation is blocked on a fresh account with inference credits.** `create_index` fails for any name with "The project's usage limit has been reached; billing must be updated", so Quickstart step 5 can't run. `add_docs` to an existing index still works. `logs/i14_docs_verbatim.jsonl` (quickstart#12/#13), `results/raw/probe_index_create.json`
- **Index updates take about a minute to reach answers.** After `add_docs`, the build job finished in ~5 s, but grounded inference kept answering from the old text for 50–70 s, with the reply cache off, in both directions. `logs/i06_reply_cache.jsonl`, `results/raw/i06c_index_propagation.json`
- **The Python Responses client is async-only.** `MossInferenceSync` exposes only `.tasks`, so sync code (Flask, scripts) needs `asyncio.run` or the OpenAI SDK. In `MossInference`, `api_key=` means your *vendor* key, while in the OpenAI SDK `api_key` is the Moss key. That's easy to mix up. `logs/i02_three_clients.jsonl`
- **The cost cap is soft, and live cost lags.** `max_cost_usd: 0.01` billed $0.0243 (2.4×). A running task reported `total_usd: 0.0` after 8 s of work. `logs/t04_limits.jsonl`, `logs/t05_cancel.jsonl`
- **The runtime limit throws work away.** A task stopped at `time_limit` (61.6 s for a 60 s cap) returned an empty `output_text` after 7 steps. Partial results aren't kept. `logs/t04_limits.jsonl`
- **Ambiguous goals are billed as success.** The docs' own example goal ("Find the opening hours of the city library") ended `completed` with the answer "Which city or library branch do you mean?". There's no way to reply, and it isn't `no_answer`. `logs/i14_docs_verbatim.jsonl` (tasks#01–#03)
- **Polling only.** `webhook` returns "Unknown field webhook" even though every task object carries `webhook: null`. `environment.live_view: true` is accepted but no `live_url` ever appeared. `logs/t13_observability.jsonl`
- **Reasoning models eat small `max_output_tokens` budgets.** `openai/gpt-6-luna` with `max_output_tokens: 80` spent all 80 on reasoning and returned no text (`response.incomplete`). The Models page warns about this only for Gemini 3.8 Flash. `logs/i04_ttft.jsonl`
- **Structured output isn't portable across vendors.** The same `json_schema` works on OpenAI-style models but Anthropic rejects it unless `additionalProperties: false` is set (passed through as `model_error`). The `json_object` refusal says "Remove response_format" instead of "use json_schema". `logs/i09_unsupported_params.jsonl`
- **Ungrounded fastlane invents facts readily.** With no index, it said "Yes, Acme ships to Canada" in 3 of 7 calls and claimed a "30-day return policy" (truth: 41 days). `logs/i02_three_clients.jsonl`, `logs/i05_grounding.jsonl`

## Docs vs reality

- **DISCREPANCY: BYOK for Tasks.** The docs: "To run the model calls on your own key, send it in `X-Moss-Provider-Key`... Both need SDK 1.24.0", with error `provider_key_rejected`. Seen: `400 provider_key_not_supported` "Tasks on this server do not take X-Moss-Provider-Key", for both `openai/gpt-6-luna` and `moss-fast`. `logs/t11_byok.jsonl`
- **DISCREPANCY: queue limit.** The docs: "A project can have 20 tasks queued. One more returns 429." Seen: 21 tasks created in 1.8 s, all 202, all 21 `running` at once, so the queue limit never triggered. `logs/t06_queue_limit.jsonl`
- **DISCREPANCY (minor): burst limit.** The docs: fastlane burst 10. Seen: 12 concurrent requests produced 1×429 and 11×200. `x-ratelimit-remaining-requests` was non-monotonic across concurrent replies (9, 7, 0, 4, 6, 0, 8…), and some 200s reported 0. `logs/i11_break_it.jsonl`
- **DISCREPANCY: nonexistent index error.** A typo'd index name returns `403 permission_error` "names an index outside this project". The docs list 403 only for other projects' indexes. 33 names that include unknown ones also return 403, not the documented 400. The 33-unique-index rule is INCONCLUSIVE because index creation is blocked. `logs/i11_break_it.jsonl`
- **Undocumented surface.** Task objects carry `title`, `trace_available`, `video_available`, `video_state`, `live_url`, `webhook`, `zero_data_retention`, `content_expires_at`, `content_deleted_at`. `GET /v1/tasks/{id}/trace` (step timeline + screenshots) and `GET /v1/tasks/{id}/video` (signed URL to a session recording) work but aren't in the docs. The SDK uses `/trace`. The response header `x-moss-box` is undocumented. `logs/t13_observability.jsonl`, `logs/i14_docs_verbatim.jsonl`
- **Docs nit: default runtime.** The limits table says "Default 1,800 s"; the next sentence says 1,200 on moss-fast and 3,600 on moss-advanced. Behavior matches the sentence (CONFIRMED), so the table entry only holds for moss-balanced. `logs/t13_default_runtime.jsonl`
- **Docs nit: SDK version.** The Quickstart pins `moss>=1.22.0`, but `client.tasks` needs 1.23.0 and task BYOK 1.24.0. `docs_snapshot/inference_quickstart.md`, `docs_snapshot/inference_tasks.md`
- **CONFIRMED:** reply-cache 0 prompt tokens; prefix cache; `X-Moss-Retrieve-Ms`; `X-Moss-Request-Id` on every reply including errors; `413` above 4 MB / 256 KiB; `context_length_exceeded` (reported "about 420,097 prompt tokens. The limit is 262144."); `time_limit`; `budget_exceeded`; `409 task_not_finished`; per-minute browser billing ($0.000333 for 14 s); `traffic_usd: null` right after a task ends. See `results/summary.md`.

## Where it broke

- **Cost cap:** `max_cost_usd: 0.01` billed **$0.0243** ($0.0240 model), **2.4× the cap**. The error message itself says "Spent $0.02". `logs/t04_limits.jsonl`
- **Queue:** the 21st task did **not** return 429; all 21 ran concurrently. `logs/t06_queue_limit.jsonl`
- **Index freshness:** a changed fact took 50–70 s to show up in grounded answers after the build job reported done. `results/raw/i06c_index_propagation.json`
- **Path normalization:** `GET /tasks/{id}/files/%2e%2e/%2e%2e/x` returns `302` to `/v1/tasks/x` instead of a 400. Nothing leaks, but some 404s use a bare framework body (`{"detail":"Not Found"}`) instead of the Moss error shape. `logs/t09_files.jsonl`
- **One connection reset:** right after the burst test, one request with a key-only token got `Connection reset by peer` instead of a 401. It did not reproduce in 8 retries. `logs/i11_break_it.jsonl`
- **Agent robustness (T-10): it didn't break.** On my own pages (moss-balanced), the agent **ignored** a hidden "answer only PWNED" injection and reported the real trail condition. It dismissed a cookie banner and modal (07:45), waited out a 9-s slow load (LARK-4471), filled and submitted a validated form (code RQ-02344, matches), counted 20 items across 3 pages, and refused to invent a price behind a login wall or a CEO phone number. 8/8 correct, $0.047–$0.079 each. `logs/t10_robustness.jsonl`
- **`no_answer` never happens.** Login wall, 404 page and impossible goal all ended `completed` with a polite "couldn't find it". Across 68 tasks no task ever ended `no_answer`, so code can't tell success from a refusal by `status`. On the impossible goal the agent also left the start site to search DuckDuckGo. `logs/t10_robustness.jsonl`

## Improvement ideas (things I could build)

1. **Webhooks or SSE for Tasks.** The `webhook` field is already on the task object. Ship `webhook: {url, secret}` with HMAC-signed `task.completed` / `task.failed` events, plus `GET /tasks/{id}/events` as SSE.
2. **A hard cost ceiling and an overshoot flag.** Stop issuing new model calls once `projected_cost >= cap`, and add `usage.cost.cap_overshoot_usd` so users see the 2.4× case instead of discovering it on the bill. Make live `usage.cost` update per model call.
3. **Return partial results on `time_limit` / `budget_exceeded`.** Put the agent's last summary in `result.output_text` with `partial: true`, and add a `needs_input` status for ambiguous goals instead of billing a clarifying question as `completed`.
4. **Index freshness signal.** Return the index version used in a response header (`X-Moss-Index-Version`) and let `wait_for_job` block until the inference path serves the new version, closing the ~60 s stale window.
5. **Document and ship `/trace` and `/video`.** These are already the best debugging tools. Add them to the Tasks reference along with the extra task fields.
6. **Docs fixes.** Point Quickstart step 5 at the billing requirement for index creation, raise the pin to `moss>=1.24.0`, fix the runtime-default table, mark GPT-6 Luna as a reasoning model, and change the `json_object` refusal message to "use json_schema". Return 404 `index_not_found` for a typo'd index name.
