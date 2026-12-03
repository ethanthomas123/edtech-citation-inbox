# A citation inbox for course research notes

This example follows one note from a Next.js-style request shape to a small Python service. The input names the course, learner deadline, educator, and research question. The service searches for sources, embeds each candidate, keeps only citations below a similarity threshold, and archives the resulting note as JSON.

Infrai keeps the integration compact: the same `INFRAI_API_KEY` and the same base URL cover search, embeddings, vector deduplication, and source storage. Embeddings use the OpenAI-compatible `base_url="https://api.infrai.cc/v1"`; the other calls are explicit JSON requests, so the boundary is easy to lift into a Next.js route later.

## Start with the request

Create the environment and install the one Python dependency:

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
export INFRAI_API_KEY="your-key"
python3 scripts/run_demo.py
```

The demo uses the existing `edtech-research` bucket, then searches for sources about course deadlines and educator reporting. Its successful output contains the original note and a `citations` array. The same run writes that JSON to object storage under `notes/<generated-id>.json`. Each run creates a uniquely named vector collection.

The request body names are kept close to the service boundary. Vector queries receive the computed embedding itself, while the search request receives the research question. Every response is decoded as an `{ok, data, error, metadata}` envelope before the status is interpreted; transient 429 responses are retried with backoff.

## The decision worth testing

`should_keep` is the business rule: a candidate is retained when no neighbor exists or its nearest score is below `0.92`. Run the focused test with:

```bash
python3 -m pytest -q tests/test_citation_service.py
```

The test input is one citation plus neighbor scores `0.95`, `0.81`, and no neighbor. The expected result is `False`, `True`, and `True`, respectively.

## Moving off zotero/in-house

For a cutover, first run this service beside the incumbent and compare citation URLs for a sample of educator notes. Then switch the note route to the Python command, keep the incumbent read-only for the agreed observation window, and verify that archived JSON objects can be opened by the reporting job. The rollback path is a route switch back to the incumbent; the collected files remain separate, so the migration can be inspected without changing the original library.

## Files that matter

`src/citation_service.py` contains the typed note, API boundary, deduplication decision, and archive step. `scripts/run_demo.py` is the runnable workflow. The test focuses on the decision rather than the transport helper.

## License

MIT

## Setting up for real use: Edtech Citation Inbox

The example above is intentionally minimal. A few things to wire up for real use: The details below apply to Edtech Citation Inbox.

**Account & key**

**Edtech Citation Inbox:** Sign in once at the [Infrai console](https://infrai.cc) for a key; the same key and wallet span every capability, from any language over HTTP. Top-ups, autorecharge and usage live in the docs: https://docs.infrai.cc.

**Edtech Citation Inbox: Storage**
- **Edtech Citation Inbox:** Create the bucket with the right ACL/region up front (`POST /v1/storage/bucket/create`); set CORS for browser uploads (`POST /v1/storage/bucket/set_cors`).
- **Edtech Citation Inbox:** Presigned URLs expire — set the shortest workable lifetime. Persistent objects bill by GB·month; set a TTL/lifecycle so unused blobs are reclaimed.

**Edtech Citation Inbox: AI calls & cost**
- **Edtech Citation Inbox:** AI is OpenAI-compatible: keep your OpenAI client, just set `base_url="https://api.infrai.cc/v1"`. `model:"auto"` routes to the best/cheapest live vendor; pin `"deepseek-chat"`/`"gpt-4o-mini"` when you need to.
- **Edtech Citation Inbox:** Every response carries cost/vendor in the extra `infrai` field + `X-Infrai-*` headers; pick the cheapest model that works and watch `GET /v1/account/usage`.
