import asyncio
import io
import json
import urllib.error
from pathlib import Path

import pytest

from reels import transcribe


def _response(content, finish="STOP"):
    return {"candidates": [{"finishReason": finish, "content": {"parts": [{"text": content}]}}]}


def test_gemini_segments_are_offset_and_clamped():
    payload = _response(json.dumps({"segments": [
        {"start": -3, "end": 2.5, "text": " Birinchi "},
        {"start": "00:05", "end": "00:08.5", "text": "Ikkinchi"},
        {"start": 595, "end": 640, "text": "Oxiri"},
        {"start": 610, "end": 620, "text": "Bo'lakdan tashqari"},
        {"start": 10, "end": 12, "text": "   "},
        {"start": "noto'g'ri", "end": 4, "text": "Vaqtsiz"},
    ]}))
    segments = transcribe._parse_gemini_segments(payload, 600.0, 600.0)
    assert segments == [
        {"start": 600.0, "end": 602.5, "text": "Birinchi"},
        {"start": 605.0, "end": 608.5, "text": "Ikkinchi"},
        {"start": 1195.0, "end": 1200.0, "text": "Oxiri"},
    ]


def test_gemini_segment_without_valid_end_gets_short_duration():
    payload = _response(json.dumps({"segments": [{"start": 4, "end": 3, "text": "Salom"}]}))
    assert transcribe._parse_gemini_segments(payload, 0.0, 10.0) == [
        {"start": 4.0, "end": 6.0, "text": "Salom"},
    ]


def test_gemini_markdown_fenced_json_is_parsed():
    fence = chr(96) * 3
    payload = _response(fence + 'json\n{"segments":[{"start":1,"end":2,"text":"Ha"}]}\n' + fence)
    assert transcribe._parse_gemini_segments(payload, 0.0, 10.0) == [{"start": 1.0, "end": 2.0, "text": "Ha"}]


def test_gemini_invalid_json_and_blocked_prompt_raise():
    with pytest.raises(transcribe.GeminiTranscriptionError):
        transcribe._parse_gemini_segments(_response("bu JSON emas"), 0.0, 10.0)
    with pytest.raises(transcribe.GeminiTranscriptionError):
        transcribe._parse_gemini_segments({"promptFeedback": {"blockReason": "SAFETY"}}, 0.0, 10.0)
    with pytest.raises(transcribe.GeminiTranscriptionError):
        transcribe._parse_gemini_segments(_response("{}", finish="SAFETY"), 0.0, 10.0)


def test_gemini_empty_segments_are_allowed_for_silent_chunk():
    assert transcribe._parse_gemini_segments(_response('{"segments":[]}'), 0.0, 10.0) == []


class _FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def test_gemini_request_retries_429_then_succeeds(monkeypatch):
    calls = []
    sleeps = []

    def fake_urlopen(request, timeout):
        calls.append(request)
        if len(calls) == 1:
            raise urllib.error.HTTPError(request.full_url, 429, "Too Many Requests", {"Retry-After": "3"}, io.BytesIO(b"{}"))
        return _FakeResponse(json.dumps({"ok": True}).encode())

    monkeypatch.setattr(transcribe.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(transcribe.time, "sleep", lambda seconds: sleeps.append(seconds))
    assert transcribe._gemini_request({"a": 1}, "AQ.test", "gemini-3.5-flash-lite") == {"ok": True}
    assert len(calls) == 2
    assert sleeps == [3.0]
    assert calls[0].get_header("X-goog-api-key") == "AQ.test"
    assert "key=" not in calls[0].full_url


def test_gemini_request_does_not_retry_client_errors(monkeypatch):
    calls = []

    def fake_urlopen(request, timeout):
        calls.append(request)
        raise urllib.error.HTTPError(request.full_url, 400, "Bad Request", {}, io.BytesIO(b"bad"))

    monkeypatch.setattr(transcribe.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(transcribe.time, "sleep", lambda seconds: None)
    with pytest.raises(transcribe.GeminiTranscriptionError):
        transcribe._gemini_request({}, "AQ.test", "gemini-3.5-flash-lite")
    assert len(calls) == 1


def _prepare_audio(monkeypatch, tmp_path, duration=30.0):
    def fake_extract(video, output):
        Path(output).write_bytes(b"audio")

    def fake_split(command, **kwargs):
        Path(command[-1]).write_bytes(b"chunk")

    monkeypatch.setattr(transcribe, "_extract_audio", fake_extract)
    monkeypatch.setattr(transcribe, "_probe_duration", lambda audio: duration)
    monkeypatch.setattr(transcribe.subprocess, "run", fake_split)


def test_gemini_is_primary_and_result_is_translated(monkeypatch, tmp_path):
    _prepare_audio(monkeypatch, tmp_path)
    used = []

    def fake_gemini(chunk, offset, length, key, model):
        used.append(("gemini", key, model))
        return [{"start": 1.0, "end": 2.0, "text": "Hello"}]

    def fake_groq(*args):
        used.append(("groq",))
        return []

    monkeypatch.setattr(transcribe, "_gemini_transcribe_chunk", fake_gemini)
    monkeypatch.setattr(transcribe, "_transcribe_chunk", fake_groq)
    monkeypatch.setattr(transcribe, "_translate_segments", lambda segments, key, model: [
        {**segment, "text": "Salom"} for segment in segments
    ])
    result = asyncio.run(transcribe.transcribe_to_uzbek(
        tmp_path / "v.mp4", tmp_path, "groq-key", "deepseek-key", gemini_key="AQ.gemini",
    ))
    assert result == [{"start": 1.0, "end": 2.0, "text": "Salom"}]
    assert used == [("gemini", "AQ.gemini", transcribe.DEFAULT_GEMINI_MODEL)]


def test_groq_is_used_when_only_groq_key_is_set(monkeypatch, tmp_path):
    _prepare_audio(monkeypatch, tmp_path)
    used = []
    monkeypatch.setattr(transcribe, "_gemini_transcribe_chunk", lambda *a: used.append("gemini") or [])
    monkeypatch.setattr(transcribe, "_transcribe_chunk", lambda chunk, offset, key: used.append("groq") or [
        {"start": 0.0, "end": 1.0, "text": "Hi"}
    ])
    monkeypatch.setattr(transcribe, "_translate_segments", lambda segments, key, model: segments)
    asyncio.run(transcribe.transcribe_to_uzbek(tmp_path / "v.mp4", tmp_path, "groq-key", "deepseek-key"))
    assert used == ["groq"]


def test_groq_fallback_when_gemini_fails(monkeypatch, tmp_path):
    _prepare_audio(monkeypatch, tmp_path, duration=1300.0)
    used = []

    def fake_gemini(chunk, offset, length, key, model):
        used.append("gemini")
        raise transcribe.GeminiTranscriptionError("limit")

    def fake_groq(chunk, offset, key):
        used.append("groq")
        return [{"start": offset, "end": offset + 1, "text": "Hi"}]

    monkeypatch.setattr(transcribe, "_gemini_transcribe_chunk", fake_gemini)
    monkeypatch.setattr(transcribe, "_transcribe_chunk", fake_groq)
    monkeypatch.setattr(transcribe, "_translate_segments", lambda segments, key, model: segments)
    result = asyncio.run(transcribe.transcribe_to_uzbek(
        tmp_path / "v.mp4", tmp_path, "groq-key", "deepseek-key", gemini_key="AQ.gemini",
    ))
    assert used == ["gemini", "groq", "groq", "groq"]
    assert len(result) == 3


def test_gemini_failure_without_groq_raises(monkeypatch, tmp_path):
    _prepare_audio(monkeypatch, tmp_path)

    def fake_gemini(*args):
        raise transcribe.GeminiTranscriptionError("limit")

    monkeypatch.setattr(transcribe, "_gemini_transcribe_chunk", fake_gemini)
    with pytest.raises(transcribe.GeminiTranscriptionError):
        asyncio.run(transcribe.transcribe_to_uzbek(
            tmp_path / "v.mp4", tmp_path, "", "deepseek-key", gemini_key="AQ.gemini",
        ))


def test_missing_transcription_keys_raise(tmp_path):
    with pytest.raises(RuntimeError, match="GEMINI_API_KEY yoki GROQ_API_KEY"):
        asyncio.run(transcribe.transcribe_to_uzbek(tmp_path / "v.mp4", tmp_path, "", "deepseek-key"))
    with pytest.raises(RuntimeError, match="DEEPSEEK_API_KEY"):
        asyncio.run(transcribe.transcribe_to_uzbek(tmp_path / "v.mp4", tmp_path, "", "", gemini_key="AQ.x"))


def test_worker_module_runs_main():
    source = Path("reels/worker.py").read_text()
    assert 'if __name__ == "__main__":' in source
    assert "asyncio.run(main())" in source


def test_cryptg_is_required_and_importable():
    assert "cryptg" in Path("requirements.txt").read_text()
    import cryptg  # noqa: F401
    from telethon.crypto import aes
    assert aes.cryptg is cryptg
