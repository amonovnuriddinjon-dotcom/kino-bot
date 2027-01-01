import wave
from pathlib import Path

from reels.tts import (
    align_script_words,
    choose_tts_engine,
    pcm_to_wav,
    proportional_word_timings,
)


def test_engine_selection_and_fallback():
    assert choose_tts_engine("gemini", "AQ.key") == "gemini"
    assert choose_tts_engine("edge", "AQ.key") == "edge"
    assert choose_tts_engine("gemini", "") == "edge"
    assert choose_tts_engine("", "AQ.key") == "gemini"


def test_pcm_to_wav_writes_riff_header(tmp_path):
    pcm = b"\x00\x01" * 2400
    output = pcm_to_wav(pcm, tmp_path / "voice.wav")
    with wave.open(str(output), "rb") as handle:
        assert handle.getnchannels() == 1
        assert handle.getsampwidth() == 2
        assert handle.getframerate() == 24000
        assert handle.getnframes() == 2400

    already = tmp_path / "ready.wav"
    pcm_to_wav(output.read_bytes(), already)
    assert already.read_bytes()[:4] == b"RIFF"


def test_proportional_timing_fallback_covers_duration():
    text = "Bu odam xato qildi. Keyin u qochdi."
    timed = proportional_word_timings(text, 4.0, [(0.0, 2.0), (2.0, 4.0)])
    assert timed[0]["start"] == 0.0
    assert timed[-1]["end"] == 4.0
    assert all(item["end"] > item["start"] for item in timed)
    words = [item["text"] for item in timed]
    assert words[0] == "Bu"
    assert "qochdi." in words[-1] or words[-1].startswith("qochdi")


def test_align_script_words_uses_whisper_then_fills_gaps():
    script = "Josus uyga kirdi"
    whisper = [
        {"text": "Josus", "start": 0.1, "end": 0.5},
        {"text": "kirdi", "start": 1.1, "end": 1.5},
    ]
    aligned = align_script_words(script, whisper, 1.6)
    assert [item["text"] for item in aligned] == ["Josus", "uyga", "kirdi"]
    assert aligned[0]["start"] == 0.1
    assert aligned[2]["start"] == 1.1
    assert aligned[1]["start"] is not None
    assert aligned[1]["end"] >= aligned[1]["start"]
