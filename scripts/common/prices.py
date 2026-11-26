"""Moss Inference price table, USD per 1M tokens.

Copied from https://docs.moss.dev/docs/inference/models.md ("as of 2026-11-05"),
fetched 2026-11-26. Snapshot of the page: docs_snapshot/inference_models.md.
Retrieval: $0.50 per 1,000 (docs/inference/pricing.md).
Cache-write prices are listed for reference but cannot be derived from `usage`,
so cost estimates below ignore them (they only apply to vendor prompt caching).
"""

PRICES_FETCHED = "2026-11-26"
PRICES_AS_OF = "2026-11-05"

RETRIEVAL_USD = 0.50 / 1000

# model id: (input, cached_input, cache_write or None, output)
PRICES = {
    "moss/fastlane-1": (0.25, 0.03, None, 1.75),
    "openai/gpt-6-luna": (0.10, 0.01, 0.125, 0.50),
    "openai/gpt-6.1-terra": (1.00, 0.05, 1.25, 5.00),
    "openai/gpt-6.1-sol": (2.00, 0.10, 2.50, 10.00),
    "openai/gpt-6-astra": (10.00, 1.00, 12.50, 50.00),
    "anthropic/claude-haiku-5.5": (0.10, 0.01, 0.125, 0.50),
    "anthropic/claude-sonnet-5.5": (2.00, 0.10, 2.50, 10.00),
    "anthropic/claude-opus-5.5": (4.00, 0.20, 5.00, 20.00),
    "anthropic/claude-fable-5.1": (10.00, 0.25, 12.50, 50.00),
    "google/gemini-3.8-flash": (0.75, 0.075, 0.75, 3.75),
    "google/gemini-3.5-flash-lite": (0.30, 0.03, 0.30, 2.50),
    "google/gemini-4-argon": (2.00, 0.10, 2.00, 10.00),
    "z-ai/glm-5.3": (0.084, 0.083, None, 1.68),
    "z-ai/glm-5.3-flash": (0.18, 0.036, None, 0.60),
    "moonshotai/kimi-k3": (0.29, 0.25, None, 12.96),
    "deepseek/deepseek-v4.1-flash": (0.054, 0.0072, None, 0.60),
    "deepseek/deepseek-v4.1-flash-1017": (0.18, 0.0036, None, 0.72),
    "minimax/minimax-m3.1-flash": (0.09, 0.009, None, 0.36),
    "qwen/qwen3.8-flash": (0.18, 0.019, None, 0.56),
}
ALIASES = {"moss": "moss/fastlane-1"}


def token_cost(model: str, input_tokens: int, cached_tokens: int, output_tokens: int) -> float:
    model = ALIASES.get(model, model)
    if model not in PRICES:
        # Unknown model: price at the most expensive listed rate so the budget stays safe.
        inp, cached, _, out = (10.00, 1.00, None, 50.00)
    else:
        inp, cached, _, out = PRICES[model]
    uncached = max(input_tokens - cached_tokens, 0)
    return (uncached * inp + cached_tokens * cached + output_tokens * out) / 1_000_000
