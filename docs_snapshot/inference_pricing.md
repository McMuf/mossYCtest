> ## Documentation Index
> Fetch the complete documentation index at: https://docs.moss.dev/llms.txt
> Use this file to discover all available pages before exploring further.

# Pricing

> How Moss Inference bills: credits, tokens, prompt caching, retrievals, browser tasks and your own vendor key.

Moss Inference bills tokens and retrievals from your credits. This page covers credits, the `moss/fastlane-1` prices, vendor models, your own key, caching and browser tasks.

## Credits

Inference bills from credits on every plan, with no included allowance.

* Buy credits on the Billing page of the [Moss portal](https://portal.usemoss.dev). The minimum purchase is \$5.
* Set auto-reload on the same page.
* Only organization owners can buy credits.

> [!WARNING]
>
> When your credits run out, requests return `429 usage_limit_exceeded` until you add credits.

## The Moss model

| Item | Price |
| - | - |
| Input tokens | \$0.25 / 1M tokens |
| Cached input tokens | \$0.03 / 1M tokens |
| Output tokens | \$1.75 / 1M tokens |
| Retrieval | \$0.50 / 1k retrievals |

Tokens are the `usage` counts of each reply. Input tokens include the retrieved facts.

## Vendor models on the Moss key

A vendor model called without your own key bills your credits per token. [Models](https://docs.moss.dev/docs/inference/models.md#model-table) lists the input, cached input, cache write and output prices of each model. These are the Chat Completions and Responses prices, where the GPT-6 family bills at the vendor's list price. A [browser task](#browser-tasks) bills every model at the model's token cost plus 20%.

Retrievals bill at the same price as on `moss/fastlane-1`.

## Your own key

With your own key in `X-Moss-Provider-Key`, the vendor bills the tokens to your vendor account. On Chat Completions and Responses, Moss bills only the retrievals. On a browser task, Moss bills a 20% fee on the vendor's charge. See [Bring your own key](https://docs.moss.dev/docs/inference/bring-your-own-key.md).

## Prompt caching

Prompt tokens a model already holds from an earlier call bill at the cached input price.

* On `moss/fastlane-1`, these are in the prefix cache, such as a repeated system prompt or the earlier turns of a conversation.
* The Chat Completions field `usage.prompt_tokens_details.cached_tokens` counts them, and Responses uses `usage.input_tokens_details.cached_tokens`. The rest of the prompt bills at the input price.
* Where a model lists a cache-write price, prompt tokens written to the vendor's cache bill at that price.

The reply cache is separate. It answers a repeated request without a model call, and the reply reports 0 prompt tokens (`usage.prompt_tokens` on Chat Completions, `usage.input_tokens` on Responses). A reply-cache hit is free.

## Retrievals

A retrieval is one search of your indexes: the search that `X-Moss-Indexes` runs before the model, or one call of the [Moss search tool](https://docs.moss.dev/docs/inference/moss-search.md) that an index answered. It bills the same on every model, your own key included.

* The price is \$0.50 / 1k retrievals.
* A call that names no index in `X-Moss-Indexes` and has no `moss_search` tool has no search and no retrieval charge.
* A reply-cache hit is not a retrieval.

[Ground answers in your indexes](https://docs.moss.dev/docs/inference/retrieval.md) covers choosing indexes.

## Browser tasks

A [browser task](https://docs.moss.dev/docs/inference/tasks.md) bills its model calls and its cloud browser, even if it fails or is cancelled.

| Item | Price |
| - | - |
| Model calls, on the Moss key | The model's token cost plus 20% |
| Model calls, on [your own key](https://docs.moss.dev/docs/inference/bring-your-own-key.md) | A fee of 20% of the vendor's charge. The vendor bills the tokens to you. |
| Cloud browser time | \$0.02 / hour, billed per minute, rounded up |
| Cloud browser traffic | \$5 / GB |

Each task reports its cost in `usage.cost`. `traffic_usd` can be `null` for a few hours after a task ends.

## Usage

Inference is not billed as session minutes. The Usage page in the [Moss portal](https://portal.usemoss.dev) shows inference tokens per model and retrievals, and browser tasks under Browser tasks: tokens per model, Cloud browser time in hours and Cloud browser traffic in GB.


This documentation is built and hosted on [Mintlify](https://mintlify.com), a developer documentation platform.