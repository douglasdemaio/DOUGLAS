# Pass Ref2VA reference placeholders to the endpoint

Date: 2026-12-12

## Goal

Make the opt-in H3-DO endpoint path carry the reference placeholders required by
Ref2VA manifest items. Offline replay already validates and scores these items;
the endpoint request currently omits their references. This is one research/eval
correctness concern.

## Chosen approach

Add a conditional `references` field to the endpoint JSON body only when the
manifest item has `task: ref2va`. Existing `t2va` request bodies remain
unchanged. Do not send the entire manifest item: the endpoint contract should
stay explicit and avoid unrelated fields or future schema drift.

## Request contract

The existing Ref2VA fields remain unchanged:

- `id`
- `prompt_id`
- `seed`
- `task`
- `duration_seconds`
- `resolution`

Ref2VA requests additionally contain `references`, copied from the manifest
item. Each reference is an object with only the already-validated `id` and
`type` fields. For example:

```json
{
  "id": "h3do-ref2va-002",
  "prompt_id": "p006",
  "seed": 1,
  "task": "ref2va",
  "duration_seconds": 4,
  "resolution": {"width": 768, "height": 432},
  "references": [
    {"id": "ref-img-006", "type": "image"},
    {"id": "ref-aud-006", "type": "audio"}
  ]
}
```

No prompt text, adapter paths, media bytes, reference URLs, tokens, or other
secrets are added to the body. Reference placeholders describe routing inputs;
they do not cause the harness to fetch or decode media.

## Implementation

In `endpoint_engine()` in `evals/h3do/tools/baseline.py`, construct the existing
body as before. When `item.get("task") == "ref2va"`, add a fresh list of
`{"id": ..., "type": ...}` objects from `item["references"]`. Copying only those
fields keeps the request contract narrow and avoids mutating manifest data.

Manifest validation already rejects missing references, invalid reference types,
and prompt/item reference mismatches before the endpoint engine runs. Its error
handling and fail-closed behavior remain unchanged. This change adds no new
runtime validation path and no new dependency.

## Tests

Extend `tests/test_h3do_eval.py` with mocked, no-network endpoint tests:

1. Call a Ref2VA item through `endpoint_engine()` with a mocked
   `urllib.request.urlopen` response and decode the outgoing request body.
   Assert that `references` exactly matches the manifest item's ID+type
   placeholders and that no token appears in the body.
2. Call a t2va item through the same mocked path and assert that its body has
   no `references` key and retains the existing fields.
3. Continue using the existing endpoint response/error tests without contacting
   a hosted service.

Update `evals/h3do/README.md` to document that Ref2VA requests include ID+type
reference placeholders and that the harness never fetches them.

## Files changed

- `evals/h3do/tools/baseline.py` — conditional Ref2VA request field.
- `tests/test_h3do_eval.py` — mocked payload assertions.
- `evals/h3do/README.md` — endpoint request contract documentation.

## Verification

1. `make check` passes with no hosted calls.
2. `make h3do-eval SEEDS=3` remains green with six items, zero failures, and
   unchanged offline metrics.
3. No result artifacts, generated media, weights, or secrets are committed.

## Non-goals

- No real endpoint call.
- No adapter identity or prompt-text payload expansion.
- No media upload, URL support, reference downloading, or reference encoding.
- No changes to t2va request payloads, scoring, aggregation, seeds, tolerances,
  fixtures, endpoint response handling, training, promotion, or frozen evals.
