> ## Documentation Index
> Fetch the complete documentation index at: https://docs.moss.dev/llms.txt
> Use this file to discover all available pages before exploring further.

# Moss REST API authentication

> How to authenticate requests to the Moss Control Plane API.

All mutating and read operations are routed through `POST /v1/manage` and require both of the following:

* `projectId` field in the JSON body.
* `x-project-key` header containing the project access key.
* Optionally, the `x-service-version` header set to `v1`. A request without it reaches v1 too.

The service verifies the credentials before running the requested action. Invalid credentials return `403 Forbidden` with a JSON error payload.

```bash theme={null}
curl -X POST "https://service.usemoss.dev/v1/manage" \
  -H "Content-Type: application/json" \
  -H "x-service-version: v1" \
  -H "x-project-key: moss_access_key_xxxxx" \
  -d '{
    "action": "listIndexes",
    "projectId": "project_123"
  }'
```


This documentation is built and hosted on [Mintlify](https://mintlify.com), a developer documentation platform.