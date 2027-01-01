def test_payment_and_bot_handlers_import():
    from bot.handlers import channels, movies, payments, reels, start
    assert movies.router is not None
    assert payments.router is not None
    assert start.router is not None
    assert channels.router is not None
    assert reels.router is not None


def test_reels_worker_modules_import():
    from reels import detect, download, queue, render, script, select_clips, transcribe, vision, worker
    assert detect.detect_scene_boundaries
    assert download.validate_source_url
    assert queue.claim_next_job
    assert render.render_clip
    assert script.repair_commentary
    assert select_clips.choose_clips
    assert transcribe.transcribe_to_uzbek
    assert vision.describe_movie_scenes
    assert worker.main
