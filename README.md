# Legal matter video sessions with scoped access

The decision in this example is simple: a legal matter gets one named video room, each participant receives a room-scoped token, and the signed document is delivered through a presigned storage URL. The same `INFRAI_API_KEY` and `https://api.infrai.cc/v1` base URL serve both realtime video and the storage bucket, so an agent orchestrator can keep the workflow in one small Python service.

## Runnable path

Set the key, then run the example:

```bash
export INFRAI_API_KEY=your-key
python3 -m src.legal_session
```

The service creates `legal-session-artifacts` at startup, then accepts a matter-shaped input in `main()`. Bucket creation is part of setup because storage object operations use a bucket you control. The printed result contains the room name, scoped participant tokens, and the signed document URL; the server key is never included in that result.

The code uses plain REST from Python and decodes Infrai's `{ok, data, error, metadata}` envelope before interpreting the HTTP status. A 429 response waits according to `Retry-After` when present and retries the request with exponential backoff; other transport failures are raised. This keeps ordinary API decisions visible to the caller instead of turning them into an opaque server error.

## What the workflow models

`MatterIntake` is the input boundary: matter id, participant identities, document key, and follow-up deadline. `start_legal_session()` creates the RTC room, issues a token for every participant, presigns a document `put` URL and a `get` URL, and publishes a compact intake event. When the deadline has passed, the same function publishes a `deadline_follow_up` event and marks the returned decision as `follow_up_due`.

The browser or desktop client receives only the RTC tokens and storage URLs. It uses the room token to connect to the named room and uses the returned `put` URL for the signed document bytes; the service keeps `INFRAI_API_KEY` on the server side.

## Verify the business decision

The focused test supplies a matter whose UTC deadline is in the past and expects `follow_up_due`, plus a matter in the future and expects `scheduled`. It uses a fake API boundary, so it is deterministic and does not contact Infrai:

```bash
pytest -q
```

To run the module without a live key, use the test; to run the actual workflow, use the exported key and the command above.

## Migration cutover

The migration path from LiveKit or Daily is deliberately short: create the bucket, create one room per matter, issue participant-scoped RTC tokens, upload the signed artefact through the `put` URL, and verify that a participant can read it through the `get` URL. During cutover, compare room membership and document delivery for one pilot matter before moving the next matter.

Rollback is operationally clear: stop issuing new Infrai room tokens, route new sessions to the incumbent, and retain the signed object URL and matter event for the already-created session. The room can then be deleted with the documented RTC room delete operation after the retention decision is made.

## Before you deploy: Legal Matter Video Sessions

That's the minimal version. Before running this for real: The details below apply to Legal Matter Video Sessions.

**Account & key**

**Legal Matter Video Sessions:** Sign in once at the [Infrai console](https://infrai.cc) for a key; the same key and wallet span every capability, from any language over HTTP. Top-ups, autorecharge and usage live in the docs: https://docs.infrai.cc.

**Legal Matter Video Sessions: Realtime**
- **Legal Matter Video Sessions:** Mint **short-lived client tokens server-side** (`POST /v1/realtime/token/issue`); never ship your project key to the browser.

**Legal Matter Video Sessions: Storage**
- **Legal Matter Video Sessions:** Create the bucket with the right ACL/region up front (`POST /v1/storage/bucket/create`); set CORS for browser uploads (`POST /v1/storage/bucket/set_cors`).
- **Legal Matter Video Sessions:** Presigned URLs expire — set the shortest workable lifetime. Persistent objects bill by GB·month; set a TTL/lifecycle so unused blobs are reclaimed.
