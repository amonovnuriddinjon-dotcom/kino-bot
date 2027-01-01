"""Draw one 1080x1920 battle frame with Pillow."""
from __future__ import annotations

import math

from PIL import Image, ImageChops, ImageDraw, ImageFont

from battle_shorts.config import HEIGHT, WIDTH
from battle_shorts.fonts import bold_font_path
from battle_shorts.physics import tangent_points
from battle_shorts.sim import ARENA_CX, ARENA_CY, ARENA_R, INTRO_SECONDS, BattleState

FONT_LG = None
FONT_MD = None
FONT_SM = None
SAFE_TOP = 220
SAFE_BOTTOM = 1480
SAFE_RIGHT = WIDTH - 140


def _fonts():
    global FONT_LG, FONT_MD, FONT_SM
    if FONT_LG is None:
        path = bold_font_path()
        FONT_LG = ImageFont.truetype(path, 64)
        FONT_MD = ImageFont.truetype(path, 36)
        FONT_SM = ImageFont.truetype(path, 26)
    return FONT_LG, FONT_MD, FONT_SM


def _hex(color: str) -> tuple[int, int, int]:
    text = color.lstrip("#")
    if len(text) == 3:
        text = "".join(ch * 2 for ch in text)
    return tuple(int(text[i:i + 2], 16) for i in (0, 2, 4))


def _fit_font(draw: ImageDraw.ImageDraw, text: str, max_width: int, start: int = 64) -> ImageFont.FreeTypeFont:
    size = start
    path = bold_font_path()
    while size > 28:
        font = ImageFont.truetype(path, size)
        bbox = draw.textbbox((0, 0), text, font=font)
        if bbox[2] - bbox[0] <= max_width:
            return font
        size -= 2
    return ImageFont.truetype(path, 28)


def _paste_avatar(canvas: Image.Image, avatar: Image.Image, x: float, y: float, radius: int, color: str, dim: bool = False) -> None:
    sprite = avatar.resize((radius * 2, radius * 2), Image.Resampling.LANCZOS)
    if dim:
        sprite = Image.blend(sprite, Image.new("RGBA", sprite.size, (0, 0, 0, 180)), 0.55)
    glow = ImageDraw.Draw(canvas, "RGBA")
    rgb = _hex(color)
    glow.ellipse((x - radius - 10, y - radius - 10, x + radius + 10, y + radius + 10), outline=rgb + (90,), width=10)
    canvas.paste(sprite, (int(x - radius), int(y - radius)), sprite)
    ImageDraw.Draw(canvas).ellipse((x - radius, y - radius, x + radius, y + radius), outline=color, width=7)


def draw_frame(state: BattleState, avatars: list[Image.Image]) -> Image.Image:
    canvas = Image.new("RGB", (WIDTH, HEIGHT), (8, 8, 10))
    draw = ImageDraw.Draw(canvas, "RGBA")
    font_lg, font_md, font_sm = _fonts()
    shake_x = int(math.sin(state.time * 40) * 12 * state.shake)
    shake_y = int(math.cos(state.time * 36) * 10 * state.shake)

    title_font = _fit_font(draw, state.title, 900, 64)
    bbox = draw.textbbox((0, 0), state.title, font=title_font)
    draw.text(((WIDTH - (bbox[2] - bbox[0])) / 2, SAFE_TOP), state.title, fill="white", font=title_font)
    left = sum(1 for fighter in state.fighters if fighter.body.alive)
    remain = max(0, int(math.ceil(state.planned_end - state.time)))
    counter = f"{left} LEFT  •  0:{remain:02d}"
    bbox = draw.textbbox((0, 0), counter, font=font_md)
    draw.text(((WIDTH - (bbox[2] - bbox[0])) / 2, SAFE_TOP + 78), counter, fill=(230, 230, 230), font=font_md)

    if state.mode == "duel":
        _draw_hp_bars(draw, state, font_sm)

    if state.phase == "intro":
        _draw_wheel(draw, state)
        pop = 1.0 + 0.18 * math.sin(state.time * 14)
        label = str(state.countdown)
        font = ImageFont.truetype(bold_font_path(), int(84 * pop))
        bbox = draw.textbbox((0, 0), label, font=font)
        draw.text(((WIDTH - (bbox[2] - bbox[0])) / 2, ARENA_CY - 340), label, fill="white", font=font)
        return canvas

    if state.phase == "outro" and state.winner is not None:
        _draw_winner(canvas, draw, state, avatars, font_lg, font_md)
        return canvas

    if state.mode == "duel":
        _draw_road(draw, shake_x, shake_y)
    else:
        _draw_arena_ring(draw, state, shake_x, shake_y)
        canvas = _draw_laser_fans(canvas, state, shake_x, shake_y)
        draw = ImageDraw.Draw(canvas, "RGBA")

    for pickup in state.pickups:
        _draw_pickup(draw, pickup, font_sm)

    for wave in state.shockwaves:
        rgb = _hex(wave.color)
        draw.ellipse(
            (wave.x - wave.radius, wave.y - wave.radius, wave.x + wave.radius, wave.y + wave.radius),
            outline=rgb + (180,), width=6,
        )

    for beam in state.beams:
        draw.line((beam.x1, beam.y1, beam.x2, beam.y2), fill=_hex(beam.color) + (220,), width=8)

    for index, fighter in enumerate(state.fighters):
        if not fighter.body.alive:
            continue
        x = fighter.body.x + shake_x
        y = fighter.body.y + shake_y
        _paste_avatar(canvas, avatars[index], x, y, int(fighter.body.radius), fighter.border)
        if fighter.attack > 0:
            _draw_attack(draw, fighter)
        hp = str(max(0, int(fighter.hp)))
        bbox = draw.textbbox((0, 0), hp, font=font_sm)
        hp_y = min(y + fighter.body.radius + 6, ARENA_CY + state.world.radius - 28)
        hp_x = min(max(x, ARENA_CX - state.world.radius + 20), ARENA_CX + state.world.radius - 20)
        draw.text((hp_x - (bbox[2] - bbox[0]) / 2, hp_y), hp, fill="white", font=font_sm)

    for particle in state.particles:
        r = max(2, int(particle.size * particle.life))
        draw.ellipse((particle.x - r, particle.y - r, particle.x + r, particle.y + r), fill=_hex(particle.color) + (210,))

    if state.flash > 0:
        flash = Image.new("RGB", canvas.size, (255, 255, 255))
        canvas = Image.blend(canvas, flash, min(0.35, state.flash))

    _draw_bottom_row(canvas, ImageDraw.Draw(canvas, "RGBA"), state, avatars, font_sm)
    return canvas


def _draw_arena_ring(draw: ImageDraw.ImageDraw, state: BattleState, shake_x: int, shake_y: int) -> None:
    radius = state.world.radius
    box = (ARENA_CX - radius + shake_x, ARENA_CY - radius + shake_y, ARENA_CX + radius + shake_x, ARENA_CY + radius + shake_y)
    draw.ellipse(box, outline=(255, 255, 255, 50), width=22)
    draw.ellipse(box, outline="white", width=8)


def _draw_laser_fans(canvas: Image.Image, state: BattleState, shake_x: int, shake_y: int) -> None:
    overlay = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    glow = ImageDraw.Draw(overlay, "RGBA")
    for ray in state.rays:
        owner = state.fighters[ray.owner]
        if not owner.body.alive:
            continue
        age = max(0.0, state.time - ray.born)
        fade = max(0.15, 1.0 - age / ray.life)
        t1, t2 = tangent_points(owner.body.x, owner.body.y, owner.body.radius, ray.ix, ray.iy)
        rgb = _hex(owner.color)
        origin = (ray.ix + shake_x, ray.iy + shake_y)
        steps = 14
        for step in range(steps + 1):
            t = step / steps
            tx = t1[0] + (t2[0] - t1[0]) * t + shake_x
            ty = t1[1] + (t2[1] - t1[1]) * t + shake_y
            glow.line([origin, (tx, ty)], fill=rgb + (int(40 * fade),), width=7)
            glow.line([origin, (tx, ty)], fill=rgb + (int(210 * fade),), width=2)
    lit = ImageChops.add(canvas.convert("RGBA"), overlay)
    return lit.convert("RGB")


def _draw_road(draw: ImageDraw.ImageDraw, shake_x: int, shake_y: int) -> None:
    top = ARENA_CY - 250
    bottom = ARENA_CY + 430
    draw.polygon(
        [(220 + shake_x, top + shake_y), (860 + shake_x, top + shake_y), (980 + shake_x, bottom + shake_y), (100 + shake_x, bottom + shake_y)],
        fill=(42, 42, 46, 255),
    )
    draw.line((540 + shake_x, top + 20, 540 + shake_x, bottom - 20), fill=(230, 210, 80, 220), width=8)
    for y in range(int(top) + 40, int(bottom) - 20, 70):
        draw.line((530 + shake_x, y + shake_y, 550 + shake_x, y + 28 + shake_y), fill=(240, 220, 90, 200), width=6)


def _draw_wheel(draw: ImageDraw.ImageDraw, state: BattleState) -> None:
    colors = [fighter.color for fighter in state.fighters]
    start = state.time * 280
    box = (ARENA_CX - 240, ARENA_CY - 240, ARENA_CX + 240, ARENA_CY + 240)
    slice_angle = 360 / max(1, len(colors))
    for index, color in enumerate(colors):
        draw.pieslice(box, start + index * slice_angle, start + (index + 1) * slice_angle, fill=color)


def _draw_hp_bars(draw: ImageDraw.ImageDraw, state: BattleState, font) -> None:
    for index, fighter in enumerate(state.fighters[:2]):
        x = 70 if index == 0 else 560
        draw.text((x, SAFE_TOP + 130), fighter.name.upper(), fill="white", font=font)
        draw.rectangle((x, SAFE_TOP + 168, x + 450, SAFE_TOP + 204), outline="white", width=3)
        width = int(444 * max(0.0, fighter.hp) / fighter.max_hp)
        draw.rectangle((x + 3, SAFE_TOP + 171, x + 3 + width, SAFE_TOP + 201), fill=fighter.color)


def _draw_bottom_row(canvas, draw, state: BattleState, avatars, font) -> None:
    count = len(state.fighters)
    usable = SAFE_RIGHT - 40
    slot = usable / count
    y = 1360
    for index, fighter in enumerate(state.fighters):
        x = 40 + slot * index + slot / 2
        alive = fighter.body.alive
        _paste_avatar(canvas, avatars[index], x, y, 34, fighter.border, dim=not alive)
        label = "OUT" if not alive else str(max(0, int(fighter.hp)))
        bbox = draw.textbbox((0, 0), label, font=font)
        draw.text((x - (bbox[2] - bbox[0]) / 2, y + 42), label, fill=(180, 180, 180) if not alive else "white", font=font)


def _draw_winner(canvas, draw, state, avatars, font_lg, font_md) -> None:
    winner = state.fighters[state.winner]
    pulse = 1.0 + 0.07 * math.sin(state.time * 8)
    radius = int(168 * pulse)
    rgb = _hex(winner.color)
    draw.ellipse((WIDTH / 2 - radius - 36, 700 - radius - 36, WIDTH / 2 + radius + 36, 700 + radius + 36), outline=rgb + (160,), width=18)
    _paste_avatar(canvas, avatars[state.winner], WIDTH / 2, 700, radius, winner.color)
    for i in range(28):
        ang = state.time * 2 + i
        x = WIDTH / 2 + math.cos(ang) * (180 + (i % 5) * 18)
        y = 700 + math.sin(ang * 1.3) * (140 + (i % 4) * 16)
        draw.rectangle((x, y, x + 10, y + 16), fill=BRIGHT[i % len(BRIGHT)])
    draw.text((WIDTH / 2, 960), "WINNER!", fill="white", font=font_lg, anchor="mm")
    name = winner.name.upper()
    font = _fit_font(draw, name, 900, 56)
    draw.text((WIDTH / 2, 1040), name, fill=winner.color, font=font, anchor="mm")
    stat = f"{len(state.fighters)} FIGHTERS  •  {state.hits} HITS  •  {int(max(0, winner.hp))} HP LEFT"
    draw.text((WIDTH / 2, 1110), stat, fill=(220, 220, 220), font=font_md, anchor="mm")
    draw.text((WIDTH / 2, 1400), "COMMENT YOUR FAVORITE", fill="white", font=font_md, anchor="mm")
    draw.polygon([(WIDTH / 2 - 16, 1440), (WIDTH / 2 + 16, 1440), (WIDTH / 2, 1470)], fill="white")


BRIGHT = [(255, 176, 0), (0, 212, 255), (255, 79, 216), (124, 255, 107), (255, 255, 255)]


def _draw_pickup(draw: ImageDraw.ImageDraw, pickup, font) -> None:
    y = pickup.y - 30 * pickup.rise
    draw.ellipse((pickup.x - 28, y + 18, pickup.x + 28, y + 34), fill=(20, 20, 20, 160))
    kind = pickup.kind
    if kind == "sword":
        draw.polygon([(pickup.x, y - 26), (pickup.x + 8, y + 10), (pickup.x - 8, y + 10)], fill=(220, 220, 230))
        draw.rectangle((pickup.x - 12, y + 10, pickup.x + 12, y + 16), fill=(180, 140, 60))
    elif kind == "hammer":
        draw.rectangle((pickup.x - 16, y - 22, pickup.x + 16, y - 6), fill=(160, 160, 170))
        draw.rectangle((pickup.x - 4, y - 6, pickup.x + 4, y + 20), fill=(120, 80, 40))
    elif kind == "bomb":
        draw.ellipse((pickup.x - 16, y - 14, pickup.x + 16, y + 18), fill=(30, 30, 30))
        draw.line((pickup.x + 8, y - 14, pickup.x + 16, y - 26), fill=(255, 180, 40), width=3)
    elif kind == "laser":
        draw.rectangle((pickup.x - 18, y - 8, pickup.x + 16, y + 8), fill=(80, 200, 255))
        draw.polygon([(pickup.x + 16, y - 6), (pickup.x + 28, y), (pickup.x + 16, y + 6)], fill=(255, 80, 80))
    elif kind == "shield":
        draw.polygon([(pickup.x, y - 22), (pickup.x + 18, y - 8), (pickup.x + 12, y + 18), (pickup.x - 12, y + 18), (pickup.x - 18, y - 8)], fill=(80, 160, 255))
    else:
        draw.ellipse((pickup.x - 16, y - 10, pickup.x, y + 8), fill=(230, 40, 70))
        draw.ellipse((pickup.x, y - 10, pickup.x + 16, y + 8), fill=(230, 40, 70))
        draw.polygon([(pickup.x - 16, y), (pickup.x + 16, y), (pickup.x, y + 20)], fill=(230, 40, 70))


def _draw_attack(draw: ImageDraw.ImageDraw, fighter) -> None:
    x, y = fighter.body.x, fighter.body.y
    if fighter.attack_kind == "sword":
        draw.arc((x - 90, y - 90, x + 90, y + 90), 200, 340, fill=(255, 255, 255, 200), width=6)
    elif fighter.attack_kind == "hammer":
        draw.rectangle((x + 40, y - 30, x + 78, y - 8), fill=(190, 190, 200))
    elif fighter.attack_kind == "laser":
        draw.line((x, y, x + 80, y - 20), fill=(80, 220, 255), width=5)
