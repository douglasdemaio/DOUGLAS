# Add multilingual pronunciation research metrics

Date: 2026-12-12

## Goal

Make multilingual pronunciation a visible H3-DO research concern. Add a small,
deterministic speech slice whose numeric predictions expose phoneme errors and
whose reports separate pronunciation results by language. This is one
research/eval concern and does not evaluate real audio.

## Chosen approach

Extend the existing offline run rather than adding another manifest/profile.
Four new `t2va` speech items will use the existing FL2VA task path and committed
numeric fixture. Existing items, prompts, fixtures, seeds, endpoint requests,
and success semantics remain unchanged.

## Speech slice

Add one prompt and one manifest item for each language:

| Language tag | Prompt ID | Item ID |
| --- | --- | --- |
| `en-US` | `p007` | `h3do-speech-en-001` |
| `fr-FR` | `p008` | `h3do-speech-fr-001` |
| `de-DE` | `p009` | `h3do-speech-de-001` |
| `ja-JP` | `p010` | `h3do-speech-ja-001` |

Each item has `task: t2va`, `duration_seconds: 4`, no references, and a `speech`
object:

```json
{
  "language": "fr-FR",
  "target_text": "Bonjour, comment allez-vous ?"
}
```

The prompt text will include the same short spoken target and enough scene
context to remain a video-audio research prompt. Target text is metadata only;
the harness does not synthesize, transcribe, or phonemize it.

Add three fixture records per item, for seeds 1–3. The manifest will contain ten
items in total and the fixture will contain 30 records. The 12 new records use
valid existing audio/video/timing fields plus varied pronunciation error counts
so the derived metrics are not uniformly perfect.

## Prediction contract

For speech items, the prediction's `audio` object adds a `pronunciation`
object:

```json
{
  "phoneme_count": 40,
  "phoneme_errors": 3
}
```

These are precomputed numeric features. No phoneme inventory, transcript,
word-level labels, media bytes, or ASR output is introduced.

For a valid record, `phoneme_count` is a positive integer and `phoneme_errors`
is a nonnegative integer no greater than `phoneme_count`; booleans do not count
as integers. Derive:

- `phoneme_error_rate = phoneme_errors / phoneme_count`
- `pronunciation_accuracy = 1 - phoneme_error_rate`
- `pronunciation_valid = 1.0`

Missing, non-integer, negative, or otherwise inconsistent counts produce
`pronunciation_valid: 0.0`, `phoneme_error_rate: 1.0`, and
`pronunciation_accuracy: 0.0` for that speech item. Existing non-speech items
do not emit pronunciation metrics and do not require the new audio field.

Pronunciation is non-gating in this slice: invalid counts or low accuracy do
not change `format_valid` or `success_rate`. Existing audio validity, duration,
channel, sample-rate, visual, timing, and error gates remain unchanged.

## Validation and aggregation

Extend manifest validation so a `speech` object, when present, has a nonempty
BCP47-style language tag from the four-item slice and a nonempty target string.
All four new items must have speech metadata; existing items remain non-speech.
Unknown task/reference behavior remains unchanged.

Continue writing the existing overall `metrics` and `metrics_by_task`.
Pronunciation metrics enter those aggregates only for speech items. Add a
`pronunciation_by_language` scores object and a `Pronunciation by language`
Markdown table containing pronunciation validity, accuracy, and phoneme error
rate for each language. Each language aggregates its three seed means; no
cross-language weighting or composite language score is introduced.

The CLI summary remains unchanged. Run artifacts are generated locally for
verification and removed before committing.

## Files changed

- `evals/h3do/research/prompts.jsonl` — four speech prompts.
- `evals/h3do/research/eval_manifest.json` — four speech items and language
  targets.
- `evals/h3do/research/synthetic_predictions.jsonl` — 12 numeric records with
  varied phoneme counts/errors.
- `evals/h3do/tools/quality_metrics.py` — deterministic pronunciation metrics.
- `evals/h3do/tools/baseline.py` — speech metadata validation and language
  aggregation.
- `evals/h3do/tools/report.py` — pronunciation-by-language table.
- `evals/h3do/README.md` — speech target, prediction, and reporting contract.
- `README.md` — concise multilingual pronunciation scope/update.
- `tests/test_h3do_eval.py` — valid/invalid scoring, validation, fixture, and
  reporting coverage.

## Verification

1. `make check` passes with no hosted calls or new dependencies.
2. `make h3do-eval SEEDS=3` passes offline with ten items and zero failures.
3. Existing metric definitions and per-item scoring remain unchanged; overall
   aggregate means may reflect the added items. Pronunciation metrics appear
   only where speech targets exist.
4. `scores.json` and `report.md` contain all four language sections with the
   expected deterministic values.
5. No result artifacts, generated media, weights, or secrets are committed.

## Non-goals

- No ASR, phonemizer, speech synthesizer, audio decoder, or media files.
- No real endpoint call or endpoint payload changes.
- No pronunciation-based success gate in this concern.
- No new task type, adapter, language profile, dependency, training, promotion,
  signing, champion selection, or frozen eval.
- No word-level diagnostics, per-phoneme alignment, prosody, naturalness, or
  intelligibility metrics.
