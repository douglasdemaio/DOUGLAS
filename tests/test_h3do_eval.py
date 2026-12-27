"""Offline tests for the H3-DO research harness."""

from __future__ import annotations

import copy
import json

import pytest

from evals.h3do.tools import baseline, quality_metrics, report, speed_metrics
from scripts.common import ROOT, load_json, load_yaml, read_jsonl

RESEARCH = ROOT / "evals" / "h3do" / "research"
MANIFEST = RESEARCH / "eval_manifest.json"
PREDICTIONS = RESEARCH / "synthetic_predictions.jsonl"


def fixture_predictions() -> list[dict]:
    return list(read_jsonl(PREDICTIONS))


def test_manifest_and_fixture_are_consistent() -> None:
    manifest = load_json(MANIFEST)
    prompts = list(read_jsonl(RESEARCH / "prompts.jsonl"))
    predictions = fixture_predictions()
    seeds = [1, 2, 3]

    assert baseline.validate_manifest(manifest, prompts, seeds) == []
    assert len(manifest["items"]) == 10
    index = baseline.load_predictions(PREDICTIONS)
    assert set(index) == {(item["id"], seed) for item in manifest["items"] for seed in seeds}
    assert all(record["frames"] for record in predictions)

    prompt_by_id = {prompt["id"]: prompt for prompt in prompts}
    speech_items = [item for item in manifest["items"] if "speech" in item]
    assert {item["speech"]["language"] for item in speech_items} == {
        "en-US",
        "fr-FR",
        "de-DE",
        "ja-JP",
    }
    assert all(
        item["speech"]["target_text"] in prompt_by_id[item["prompt_id"]]["prompt"]
        for item in speech_items
    )


def test_validate_manifest_requires_ref2va_references() -> None:
    manifest = load_json(MANIFEST)
    prompts = list(read_jsonl(RESEARCH / "prompts.jsonl"))
    broken = copy.deepcopy(manifest)
    broken["items"][4].pop("references")

    problems = baseline.validate_manifest(broken, prompts, [1, 2, 3])
    assert any("ref2va item needs references" in problem for problem in problems)


def test_validate_manifest_checks_speech_metadata() -> None:
    manifest = load_json(MANIFEST)
    prompts = list(read_jsonl(RESEARCH / "prompts.jsonl"))
    broken = copy.deepcopy(manifest)
    broken["items"][6]["speech"]["language"] = "es-ES"
    broken["items"][6]["speech"]["target_text"] = ""

    problems = baseline.validate_manifest(broken, prompts, [1, 2, 3])
    assert any("unsupported speech language" in problem for problem in problems)
    assert any("speech target_text is required" in problem for problem in problems)

    broken["items"][6]["speech"] = None
    problems = baseline.validate_manifest(broken, prompts, [1, 2, 3])
    assert any("speech metadata must be an object" in problem for problem in problems)


def test_config_and_manifest_pin_pika_h3_flex() -> None:
    config = load_yaml(baseline.DEFAULT_CONFIG)
    manifest = load_json(MANIFEST)

    assert config["model"] == manifest["model"] == "pika-h3-flex"
    assert config["base"]["repo"] == manifest["adapter_repo"] == "Pika-Labs/Pika-H3-Flex"
    assert (
        config["base"]["revision"]
        == manifest["adapter_revision"]
        == "ca45d99f9b1d1859ffb9dc1cd6bfaaa994257f56"
    )
    assert config["base"]["adapters"]["fl2va"] == manifest["task_adapters"]["t2va"]
    assert config["base"]["adapters"]["ref2va"] == manifest["task_adapters"]["ref2va"]
    assert config["base"]["upstream"]["repo"] == manifest["upstream_base_repo"]
    assert config["base"]["upstream"]["revision"] == manifest["upstream_base_revision"]
    assert config["budget"]["training_gpu_hours"] == 0


def test_quality_metrics_penalize_bad_traces() -> None:
    manifest = load_json(MANIFEST)
    item = manifest["items"][0]
    prediction = fixture_predictions()[0]

    good = quality_metrics.score_item(prediction, item, manifest)
    assert good["format_valid"] == 1.0
    assert good["success_rate"] == 1.0
    assert good["artifact_rate"] == 0.0
    assert good["audio_video_sync"] == 1.0
    assert "pronunciation_accuracy" not in good

    bad = copy.deepcopy(prediction)
    bad["frames"][0]["valid"] = False
    bad["alignment"] = 2.0
    bad["audio"]["duration_seconds"] = 2.0
    bad["timings"]["gpu_seconds"] = 0
    bad["errors"] = ["decode failed"]
    scored = quality_metrics.score_item(bad, item, manifest)

    assert scored["format_valid"] == 1.0
    assert scored["success_rate"] == 0.0
    assert scored["prompt_alignment"] == 1.0
    assert scored["artifact_rate"] > 0.0
    assert scored["audio_video_sync"] == 0.0
    assert scored["timings_valid"] == 0.0

    malformed = dict(prediction)
    malformed.pop("audio")
    assert quality_metrics.score_item(malformed, item, manifest)["format_valid"] == 0.0


def test_pronunciation_metrics_are_deterministic_and_non_gating() -> None:
    manifest = load_json(MANIFEST)
    item = manifest["items"][6]
    prediction = next(
        record
        for record in fixture_predictions()
        if record["id"] == item["id"] and record["seed"] == 1
    )

    good = quality_metrics.score_item(prediction, item, manifest)
    assert good["pronunciation_valid"] == 1.0
    assert good["pronunciation_accuracy"] == pytest.approx(27 / 28)
    assert good["phoneme_error_rate"] == pytest.approx(1 / 28)

    bad = copy.deepcopy(prediction)
    bad["audio"]["pronunciation"]["phoneme_count"] = 0
    scored = quality_metrics.score_item(bad, item, manifest)
    assert scored["pronunciation_valid"] == 0.0
    assert scored["pronunciation_accuracy"] == 0.0
    assert scored["phoneme_error_rate"] == 1.0
    assert scored["format_valid"] == good["format_valid"] == 1.0
    assert scored["success_rate"] == good["success_rate"] == 1.0

    missing = copy.deepcopy(prediction)
    missing["audio"].pop("pronunciation")
    assert quality_metrics.score_item(missing, item, manifest)["pronunciation_valid"] == 0.0


def test_speed_metrics_throughput_and_fallback() -> None:
    scored = speed_metrics.score_timings(
        {"wall_seconds": 120.0, "gpu_seconds": 100.0, "peak_vram_gb": 21.0},
        4.0,
    )
    assert scored["output_seconds_per_gpu_second"] == pytest.approx(0.04)
    assert scored["timings_valid"] == 1.0

    missing_gpu = speed_metrics.score_timings({"wall_seconds": 120.0}, 4.0)
    assert missing_gpu["gpu_seconds"] == 120.0
    assert missing_gpu["output_seconds_per_gpu_second"] == pytest.approx(4.0 / 120.0)


def test_report_aggregate_uses_sample_std() -> None:
    metrics = report.aggregate(
        [
            {"success_rate": [1.0, 0.8]},
            {"success_rate": [0.9, 0.7]},
            {"success_rate": [1.0, 0.9]},
        ]
    )
    assert metrics["success_rate"]["values"] == pytest.approx([0.9, 0.8, 0.95])
    assert metrics["success_rate"]["std"] > 0.0


def test_baseline_cli_writes_scores_offline(tmp_path) -> None:
    out_dir = tmp_path / "run"
    assert baseline.main(["--seeds", "3", "--out", str(out_dir)]) == 0

    scores = json.loads((out_dir / "scores.json").read_text(encoding="utf-8"))
    assert scores["track"] == "h3do"
    assert scores["model"] == "pika-h3-flex"
    assert scores["config_base_revision"] == "ca45d99f9b1d1859ffb9dc1cd6bfaaa994257f56"
    assert scores["engine"] == "replay"
    assert scores["seeds"] == [1, 2, 3]
    assert scores["items"] == 10
    assert scores["failure_count"] == 0
    assert scores["metrics"]["success_rate"]["mean"] == 1.0
    assert scores["metrics"]["output_seconds_per_gpu_second"]["mean"] > 0.0
    assert set(scores["metrics_by_task"]) == {"t2va", "ref2va"}
    assert scores["metrics_by_task"]["ref2va"]["success_rate"]["mean"] == 1.0
    assert scores["metrics"]["pronunciation_valid"]["mean"] == 1.0
    assert set(scores["pronunciation_by_language"]) == {"en-US", "fr-FR", "de-DE", "ja-JP"}
    assert scores["pronunciation_by_language"]["en-US"]["pronunciation_accuracy"][
        "mean"
    ] == pytest.approx(0.9524)
    report_text = (out_dir / "report.md").read_text(encoding="utf-8")
    assert "## Metrics by task" in report_text
    assert "`ref2va`" in report_text
    assert "## Pronunciation by language" in report_text
    assert "`ja-JP`" in report_text


def test_baseline_requires_at_least_three_seeds(tmp_path) -> None:
    assert baseline.main(["--seeds", "2", "--out", str(tmp_path / "short")]) == 2


def test_endpoint_target_is_log_safe_and_https_only() -> None:
    assert (
        baseline.endpoint_target("https://example.hf.space/predict")
        == "https://example.hf.space/predict"
    )
    unsafe = (
        "http://example.hf.space/predict",
        "https://user:pass@example.hf.space/predict",
        "https://example.hf.space/predict?token=secret",
        "https://example.hf.space/predict#fragment",
    )
    for url in unsafe:
        with pytest.raises(ValueError):
            baseline.endpoint_target(url)


def test_endpoint_require_token_fails_before_request(monkeypatch, tmp_path, capsys) -> None:
    monkeypatch.delenv("H3DO_ENDPOINT_TOKEN", raising=False)
    monkeypatch.delenv("HF_TOKEN", raising=False)
    calls: list[object] = []
    monkeypatch.setattr(
        baseline.urllib.request,
        "urlopen",
        lambda *args, **kwargs: calls.append((args, kwargs)),
    )

    code = baseline.main(
        [
            "--engine",
            "endpoint",
            "--endpoint-url",
            "https://example.hf.space/predict",
            "--require-token",
            "--out",
            str(tmp_path / "run"),
        ]
    )

    assert code == 2
    assert calls == []
    assert "H3DO_ENDPOINT_TOKEN" in capsys.readouterr().err


@pytest.mark.parametrize("item_index", [0, 5, 6])
def test_endpoint_payload_reference_contract(monkeypatch, item_index: int) -> None:
    manifest = load_json(MANIFEST)
    item = manifest["items"][item_index]
    captured: dict[str, object] = {}

    class Response:
        def __enter__(self) -> Response:
            return self

        def __exit__(self, *exc_info: object) -> bool:
            return False

        def read(self) -> bytes:
            return b"{}"

    def fake_urlopen(request: object, timeout: int) -> Response:
        captured["body"] = json.loads(request.data.decode("utf-8"))  # type: ignore[attr-defined]
        captured["timeout"] = timeout
        return Response()

    monkeypatch.setattr(baseline.urllib.request, "urlopen", fake_urlopen)
    predict = baseline.endpoint_engine(
        "https://example.hf.space/predict",
        manifest,
        timeout=17,
        token="h3do-secret-sentinel",
    )

    assert predict(item, 1) == {}
    body = captured["body"]
    expected = {
        "id": item["id"],
        "prompt_id": item["prompt_id"],
        "seed": 1,
        "task": item["task"],
        "duration_seconds": item["duration_seconds"],
        "resolution": manifest["resolution"],
    }
    if item["task"] == "ref2va":
        expected["references"] = item["references"]
    if "speech" in item:
        expected["speech"] = {key: item["speech"][key] for key in ("language", "target_text")}
    assert body == expected
    assert captured["timeout"] == 17
    assert "h3do-secret-sentinel" not in json.dumps(body)


def test_endpoint_speech_payload_uses_allowlist(monkeypatch) -> None:
    manifest = load_json(MANIFEST)
    item = copy.deepcopy(manifest["items"][6])
    item["speech"]["character"] = "PWG secret character note"
    captured: dict[str, object] = {}

    class Response:
        def __enter__(self) -> Response:
            return self

        def __exit__(self, *exc_info: object) -> bool:
            return False

        def read(self) -> bytes:
            return b"{}"

    def fake_urlopen(request: object, timeout: int) -> Response:
        captured["body"] = json.loads(request.data.decode("utf-8"))  # type: ignore[attr-defined]
        return Response()

    monkeypatch.setattr(baseline.urllib.request, "urlopen", fake_urlopen)
    predict = baseline.endpoint_engine("https://example.hf.space/predict", manifest, timeout=17)

    assert predict(item, 1) == {}
    assert captured["body"]["speech"] == {
        "language": item["speech"]["language"],
        "target_text": item["speech"]["target_text"],
    }


def test_endpoint_sends_token_without_storing_it(monkeypatch, tmp_path) -> None:
    secret = "h3do-secret-sentinel"
    monkeypatch.setenv("H3DO_ENDPOINT_TOKEN", secret)
    monkeypatch.delenv("HF_TOKEN", raising=False)
    captured: dict[str, object] = {}
    template = fixture_predictions()[0]

    class Response:
        def __enter__(self) -> Response:
            return self

        def __exit__(self, *exc_info: object) -> bool:
            return False

        def read(self) -> bytes:
            return json.dumps(captured["prediction"]).encode("utf-8")

    def fake_urlopen(request: object, timeout: int) -> Response:
        body = json.loads(request.data.decode("utf-8"))  # type: ignore[attr-defined]
        captured["url"] = request.full_url  # type: ignore[attr-defined]
        captured["authorization"] = request.get_header("Authorization")  # type: ignore[attr-defined]
        prediction = copy.deepcopy(template)
        prediction["id"] = body["id"]
        prediction["seed"] = body["seed"]
        captured["prediction"] = prediction
        return Response()

    monkeypatch.setattr(baseline.urllib.request, "urlopen", fake_urlopen)
    out_dir = tmp_path / "run"

    assert (
        baseline.main(
            [
                "--engine",
                "endpoint",
                "--endpoint-url",
                "https://example.hf.space/predict",
                "--require-token",
                "--out",
                str(out_dir),
            ]
        )
        == 0
    )
    assert captured["url"] == "https://example.hf.space/predict"
    assert captured["authorization"] == f"Bearer {secret}"

    scores = json.loads((out_dir / "scores.json").read_text(encoding="utf-8"))
    assert scores["endpoint"] == {
        "url": "https://example.hf.space/predict",
        "auth_source": "H3DO_ENDPOINT_TOKEN",
        "require_token": True,
    }
    assert secret not in (out_dir / "scores.json").read_text(encoding="utf-8")
    assert secret not in (out_dir / "report.md").read_text(encoding="utf-8")


def test_endpoint_rejects_unconfigured_backend(monkeypatch, tmp_path, capsys) -> None:
    monkeypatch.setenv("H3DO_ENDPOINT_TOKEN", "h3do-secret-sentinel")
    monkeypatch.delenv("HF_TOKEN", raising=False)
    template = fixture_predictions()[0]
    template["capability"] = {
        "backend_configured": False,
        "reason": "backend URL is not configured",
    }

    class Response:
        def __enter__(self) -> Response:
            return self

        def __exit__(self, *exc_info: object) -> bool:
            return False

        def read(self) -> bytes:
            return json.dumps(template).encode("utf-8")

    monkeypatch.setattr(
        baseline.urllib.request,
        "urlopen",
        lambda *args, **kwargs: Response(),
    )
    out_dir = tmp_path / "run"

    assert (
        baseline.main(
            [
                "--engine",
                "endpoint",
                "--endpoint-url",
                "https://example.hf.space/predict",
                "--require-token",
                "--out",
                str(out_dir),
            ]
        )
        == 2
    )
    assert "backend not configured" in capsys.readouterr().err
    assert not out_dir.exists()
