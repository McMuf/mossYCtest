> ## Documentation Index
> Fetch the complete documentation index at: https://docs.moss.dev/llms.txt
> Use this file to discover all available pages before exploring further.

# Init Upload

> Get a presigned URL to upload the documents of a new index.

Initialize an upload session for creating a new index. Returns a presigned URL where you upload the index's documents, and a `jobId` to pass to `startBuild` once the upload completes.

**Required fields**: `indexName`, `modelId`, `docCount`, `dimension`

| Field | Type | Required | Notes |
| - | - | - | - |
| `indexName` | string | ✅ | Name for the new index. The name must not belong to an existing index. |
| `modelId` | string | ✅ | A built-in model such as `moss-minilm` to have Moss embed the text, or `custom` when you send your own vectors. |
| `docCount` | integer | ✅ | Number of documents in the upload, from 1 to 100,000. |
| `dimension` | integer | ✅ | `0` when Moss embeds the text. The length of your vectors when you send them. |

**Example request**

```bash theme={null}
curl -X POST "https://service.usemoss.dev/v1/manage" \
  -H "Content-Type: application/json" \
  -H "x-service-version: v1" \
  -H "x-project-key: moss_access_key_xxxxx" \
  -d '{
    "action": "initUpload",
    "projectId": "project_123",
    "indexName": "support-faq",
    "modelId": "moss-minilm",
    "docCount": 2,
    "dimension": 0
  }'
```

**Responses**

```json 200 - OK theme={null}
{
  "jobId": "a1b2c3d4-e5f6-7890-abcd-ef1234567890",
  "uploadUrl": "https://<bucket>.r2.cloudflarestorage.com/temp/<project_id>/<job_id>/upload.blob?<signed_params>",
  "expiresIn": 3600
}
```

| Field | Type | Notes |
| - | - | - |
| `jobId` | string | Use this ID with `startBuild` after uploading. |
| `uploadUrl` | string | Presigned URL to `PUT` the upload body. Expires after `expiresIn` seconds. |
| `expiresIn` | integer | Seconds until the upload URL expires (`3600`). |

## Upload body

`PUT` one binary body to `uploadUrl`. All integers are unsigned 32-bit little-endian.

| Bytes | Content |
| - | - |
| 4 | The ASCII magic `MOSS` |
| 4 | Format version, `1` |
| 4 | Number of documents in the JSON array |
| 4 | Vector dimension: `0`, or the length of each vector |
| 4 | Length in bytes of the JSON that follows |
| that length | UTF-8 JSON array of documents |
| documents × dimension × 4 | The vectors, as 32-bit little-endian floats, in the order of the documents. Absent when the dimension is `0` |

Each document is an object with a string `id`, a string `text` and an optional `metadata` object whose values are strings. IDs must be unique.

**Moss embeds the text.** Use a built-in `modelId` with `dimension` `0`, and send no vectors. The built index answers text queries in the current SDKs.

**You send the vectors.** Use `modelId` `custom` with the length of your vectors as `dimension`, and append one vector per document. Query this index with your own query embedding, since Moss cannot embed a text query for vectors it did not make.

```python Moss embeds the text theme={null}
import json
import struct
import urllib.request

docs = [
    {"id": "faq-1", "text": "Refunds take 5 to 7 business days."},
    {"id": "faq-2", "text": "You can change your plan at any time.", "metadata": {"topic": "billing"}},
]

documents = json.dumps(docs).encode("utf-8")
body = b"MOSS" + struct.pack("<IIII", 1, len(docs), 0, len(documents)) + documents

upload = urllib.request.Request(upload_url, data=body, method="PUT")
urllib.request.urlopen(upload)
```

```python You send the vectors theme={null}
import json
import struct
import urllib.request

docs = [
    {"id": "faq-1", "text": "Refunds take 5 to 7 business days."},
    {"id": "faq-2", "text": "You can change your plan at any time."},
]
vectors = [embed(doc["text"]) for doc in docs]  # your own model, all the same length
dimension = len(vectors[0])

documents = json.dumps(docs).encode("utf-8")
body = b"MOSS" + struct.pack("<IIII", 1, len(docs), dimension, len(documents)) + documents
body += b"".join(struct.pack(f"<{dimension}f", *vector) for vector in vectors)

upload = urllib.request.Request(upload_url, data=body, method="PUT")
urllib.request.urlopen(upload)
```

Then call [`startBuild`](https://docs.moss.dev/docs/api-reference/v1/index-management/startBuild) with the `jobId`.

**Errors**

* `400` when a field is missing or invalid, when `docCount` is above 100,000, or when `dimension` is `0` with `modelId` `custom`.
* `409` when an index with this name already exists. Delete it first, or choose another name.
* `409` when a build is already running for this index name.
* `403` `MODEL_NOT_ALLOWED` when the organization cannot use `modelId`.
* `429` `USAGE_LIMIT_EXCEEDED` when the project is over its usage limit.


This documentation is built and hosted on [Mintlify](https://mintlify.com), a developer documentation platform.