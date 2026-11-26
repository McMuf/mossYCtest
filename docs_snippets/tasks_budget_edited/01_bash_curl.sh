curl https://inference.moss.dev/v1/tasks \
  -H "Authorization: Bearer $MOSS_PROJECT_ID:$MOSS_PROJECT_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "goal": "Find the opening hours of the city library.",
    "environment": {"type": "browser"},
    "limits": {"max_runtime_seconds": 300, "max_cost_usd": 0.25}
  }'
