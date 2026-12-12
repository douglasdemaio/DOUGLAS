# DOUGLAS

**Daily Optimized, Unsupervised Growth via Learning And Scoring**

DOUGLAS is a small, offline research/eval harness for H3-DO. It scores
prediction records against a pinned manifest and writes deterministic run
artifacts (`scores.json` and `report.md`).

The active target is the open-weight **Pika H3 Flex** adapter pair on top of
MiniMax H3 (FL2VA for text/frame-to-video-audio, Ref2VA for
reference-to-video-audio). Pika H3 Flex is a post-trained adapter pair, not a
standalone checkpoint.

## What it does

- Loads a pinned eval manifest (`evals/h3do/research/eval_manifest.json`) and a
  matching numeric prediction fixture.
- Scores each item/seed for visual-quality signals, audio validity/sync,
  prompt-alignment input, latency/VRAM/throughput, and basic errors.
- Derives multilingual pronunciation accuracy from numeric phoneme error counts
  for English, French, German, and Japanese speech targets (no ASR or media).
- Aggregates results overall, by task slice (`t2va` / `ref2va`), and
  pronunciation by language.
- Writes `scores.json` (machine-readable, includes config/manifest hashes and
  pinned model identity) and `report.md` (human-readable summary).
- Optionally posts manifest item metadata + seed to a configured HTTPS endpoint
  and scores the returned prediction (opt-in; not used by tests).

## What it does not do

- No model-weight downloads, no video generation, no training, no promotion, no
  signing/gates.
- Tests never call a hosted endpoint.
- The committed fixture contains numeric feature traces only (no media bytes,
  weights, or customer data).

## Quickstart

```bash
make setup          # create .venv and install requirements.lock
make check          # lint + offline unit tests (CPU, hermetic)
make h3do-eval SEEDS=3
```

`make h3do-eval` scores the committed fixture (`evals/h3do/research/synthetic_predictions.jsonl`)
against the pinned manifest and writes a run directory (default
`results/h3do-baseline-<timestamp>/`) containing `scores.json` and `report.md`.
No endpoint is called.

## Active research target

| Field | Value |
|---|---|
| Adapter repo | `Pika-Labs/Pika-H3-Flex` |
| Pinned revision | `ca45d99f9b1d1859ffb9dc1cd6bfaaa994257f56` |
| Upstream base | `MiniMaxAI/MiniMax-H3` |
| Tasks | FL2VA (`t2va`) and Ref2VA (`ref2va`) |
| Training | None; research/eval only |

The pinned target is defined in `evals/h3do/config.yaml` and mirrored in
`evals/h3do/research/eval_manifest.json`. Runs record the config/manifest hash
and revision so results can be traced back to the exact target.

## Repository layout

```
evals/h3do/config.yaml          pinned target (adapter repo/revision, base, profile)
evals/h3do/research/            manifest, prompts, numeric prediction fixture
evals/h3do/tools/               baseline CLI, quality/speed scoring, report writer
scripts/common.py               shared JSON/YAML/hash helpers
tests/test_h3do_eval.py         offline harness tests
AGENTS.md                       standing constraints for agents
```

## Inputs and outputs

- **Manifest** (`evals/h3do/research/eval_manifest.json`): item IDs, prompt IDs,
  task, seeds, duration/tolerances, and pinned model identity.
- **Prompts** (`evals/h3do/research/prompts.jsonl`): authored prompt text.
- **Predictions** (fixture or endpoint response): one JSON object per line with
  `id`, `seed`, frame feature traces, alignment, audio metadata, timings, and
  errors (see `evals/h3do/README.md` for the contract).

A run writes:

- `scores.json` — aggregated metrics (overall, by task, and pronunciation by
  language), with config/manifest identity.
- `report.md` — a small Markdown summary of the same metrics.

## Endpoint runs (opt-in)

The default path is offline replay of the committed fixture. To score an
endpoint that implements the prediction contract:

```bash
H3DO_ENDPOINT_URL="https://example.hf.space/predict" \
make h3do-endpoint-eval SEEDS=3
```

Notes:
- Token is read from `H3DO_ENDPOINT_TOKEN` or `HF_TOKEN`; `--require-token`
  (used by the Make target) fails before any request if missing.
- Tokens are never printed or written to result directories; `scores.json`
  records only the env var name and a credential-free endpoint URL.
- Endpoint URLs must be absolute `https` URLs with no embedded credentials,
  query string, or fragment.
- If the endpoint reports `capability.backend_configured: false`, the run fails
  closed instead of writing misleading scores.

## Scope boundary

This repo is research/eval only. It does not train, download weights, generate
media, promote models, or produce signed/gated receipts. The retired model-track
automation and artifacts are intentionally absent; do not reintroduce them.
