from reels.detect import save_shot_cuts, load_cached_shot_cuts
from reels.render_commentary import build_audio_mix_filter, build_commentary_filter
from reels.shots import snap_clip_to_shot, snap_shots_to_cuts


def test_shot_boundary_snap_stays_inside_one_shot():
    cuts = [0.0, 4.0, 9.0, 15.0]
    start, end = snap_clip_to_shot(4.6, 8.4, cuts, 20.0)
    assert start == 4.0
    assert end <= 9.0
    assert 1.5 <= end - start <= 4.05
    snapped = snap_shots_to_cuts(
        [{"start": 4.6, "end": 10.2}],
        cuts,
        20.0,
    )
    assert snapped[0]["start"] == 4.0
    assert snapped[0]["end"] <= 9.0


def test_letterbox_layout_filter_graph():
    graph = build_commentary_filter(None, 4 / 3, "letterbox")
    assert "scale=1080:-2" in graph
    assert "pad=1080:1920:(ow-iw)/2:(oh-ih)/2:black" in graph
    assert "boxblur" not in graph
    assert "crop=" not in graph


def test_audio_mix_settings_use_configured_volumes():
    graph = build_audio_mix_filter(0.05, 0.12, True, True)
    assert "volume=0.0500" in graph
    assert "volume=0.1200" in graph
    assert "sidechaincompress" in graph
    muted = build_audio_mix_filter(0.05, 0.12, True, False)
    assert "bgm" not in muted


def test_shot_cut_cache_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setattr("reels.detect.SHOT_CACHE_DIR", tmp_path)
    save_shot_cuts(17, [0.0, 3.5, 8.0])
    assert load_cached_shot_cuts(17) == [0.0, 3.5, 8.0]
