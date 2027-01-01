import json
from pathlib import Path

import pytest

from battle_shorts.captions import build_caption
from battle_shorts.packs import load_pack, load_packs, validate_pack
from battle_shorts.physics import Body, World, seeded_rng, step_world
from battle_shorts.sim import make_battle, step_battle


PACKS = Path(__file__).resolve().parents[1] / "packs"


def test_all_packs_validate():
    packs = load_packs(PACKS)
    assert len(packs) >= 8
    for pack in packs:
        validate_pack(pack)
        assert 15 <= len(pack["entries"]) <= 40


def test_pack_validation_rejects_short_entry_list():
    pack = load_pack(PACKS / "cars.json")
    broken = dict(pack)
    broken["entries"] = pack["entries"][:3]
    with pytest.raises(ValueError, match="15"):
        validate_pack(broken)


def test_physics_step_is_deterministic():
    def run(seed: int):
        rng = seeded_rng(seed)
        world = World(100, 100, 80, [
            Body(100, 100, float(rng.uniform(-40, 40)), float(rng.uniform(-40, 40)), 10),
            Body(120, 90, float(rng.uniform(-40, 40)), float(rng.uniform(-40, 40)), 10),
        ])
        for _ in range(30):
            step_world(world, 1 / 30)
        return [(round(body.x, 5), round(body.y, 5), round(body.vx, 5), round(body.vy, 5)) for body in world.bodies]

    assert run(7) == run(7)
    assert run(7) != run(8)


def test_battle_simulation_is_deterministic():
    entries = load_pack(PACKS / "cars.json")["entries"][:8]
    first, rng_a = make_battle("rays", "TEST", entries, 11)
    second, rng_b = make_battle("rays", "TEST", entries, 11)
    for _ in range(90):
        step_battle(first, rng_a)
        step_battle(second, rng_b)
    assert [(f.body.x, f.body.y, f.hp) for f in first.fighters] == [
        (f.body.x, f.body.y, f.hp) for f in second.fighters
    ]


def test_caption_starts_with_battle_shorts_and_hashtags():
    pack = json.loads((PACKS / "footballers.json").read_text(encoding="utf-8"))
    caption = build_caption("BEST BALLON D'OR?", pack, "rays", ["Messi", "Ronaldo"])
    assert caption["caption"].startswith("[BATTLE SHORTS]")
    assert "BEST BALLON D'OR?" in caption["caption"]
    assert "#shorts" in caption["hashtags"]
    assert 8 <= len(caption["hashtags"]) <= 15
    assert caption["uzbek"]
