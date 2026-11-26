curl https://inference.moss.dev/v1/responses \
  -H "Authorization: Bearer $MOSS_PROJECT_ID:$MOSS_PROJECT_KEY" \
  -H "Content-Type: application/json" \
  -H "X-Moss-Indexes: faq" \
  -d '{
    "model": "anthropic/claude-haiku-5.5",
    "instructions": "You are the support agent for Acme.",
    "input": "Do you ship to Canada?"
  }'
