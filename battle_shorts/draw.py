"""Draw one 1080x1920 battle frame with Pillow."""
from __future__ import annotations

import math

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFont

from battle_shorts.config import HEIGHT, WIDTH
from battle_shorts.fonts import bold_font_path
from battle_shorts.sim import ARENA_CX, ARENA_CY, ARENA_R, INTRO_SECONDS, BattleState, ray_base

FONT_CACHE: dict[int, ImageFont.FreeTypeFont] = {}
ARENA_BG: Image.Image | None = None


def _font(size: int) -> ImageFont.FreeTypeFont:
    if size not in FONT_CACHE:
        FONT_CACHE[size] = ImageFont.truetype(bold_font_path(), size)
    return FONT_CACHE[size]


def _hex(color: str) -> tuple[int, int, int]:
    text = color.lstrip("#")
    if len(text) == 3:
        text = "".join(ch * 2 for ch in text)
    return tuple(int(text[i:i + 2], 16) for i in (0, 2, 4))


def _fit_font(draw: ImageDraw.ImageDraw, text: str, max_width: int, start: int = 48) -> ImageFont.FreeTypeFont:
    size = start
    while size > 26:
        font = _font(size)
        bbox = draw.textbbox((0, 0), text, font=font)
        if bbox[2] - bbox[0] <= max_width:
            return font
        size -= 2
    return _font(26)


def _arena_background() -> Image.Image:
    global ARENA_BG
    if ARENA_BG is not None:
        return ARENA_BG
    yy, xx = np.mgrid[0:HEIGHT, 0:WIDTH]
    dist = np.sqrt((xx - ARENA_CX) ** 2 + (yy - ARENA_CY) ** 2)
    t = np.clip(dist / ARENA_R, 0, 1)[..., None]
    centre = np.array([11, 16, 32], dtype=np.float32)
    edge = np.array([5, 7, 13], dtype=np.float32)
    rgb = (centre * (1 - t) + edge * t).astype(np.uint8)
    rgb[dist > ARENA_R] = 0
    ARENA_BG = Image.fromarray(rgb, "RGB")
    return ARENA_BG


def _paste_avatar(canvas: Image.Image, avatar: Image.Image, x: float, y: float, diameter: int, color: str, dim: bool = False, border: int = 4) -> None:
    sprite = avatar.resize((diameter, diameter), Image.Resampling.LANCZOS)
    if dim:
        sprite = Image.blend(sprite, Image.new("RGBA", sprite.size, (0, 0, 0, 190)), 0.6)
    radius = diameter / 2
    glow = ImageDraw.Draw(canvas, "RGBA")
    rgb = _hex(color)
    glow.ellipse((x - radius - 6, y - radius - 6, x + radius + 6, y + radius + 6), outline=rgb + (110,), width=border + 4)
    canvas.paste(sprite, (int(x - radius), int(y - radius)), sprite)
    ImageDraw.Draw(canvas).ellipse((x - radius, y - radius, x + radius, y + radius), outline=color, width=border)


def draw_frame(state: BattleState, avatars: list[Image.Image]) -> Image.Image:
    canvas = Image.new("RGB", (WIDTH, HEIGHT), (0, 0, 0))
    canvas.paste(_arena_background())
    draw = ImageDraw.Draw(canvas, "RGBA")
    shake_x = int(math.sin(state.time * 42) * 8 * state.shake)
    shake_y = int(math.cos(state.time * 37) * 6 * state.shake)

    if state.phase == "intro" and state.mode == "rays":
        _draw_intro(canvas, draw, state, avatars)
        _draw_hud(canvas, state)
        return canvas

    if state.mode == "duel" and state.phase != "outro":
        _draw_duel_hud(draw, state)

    dim = 0.30 if state.phase == "outro" else 1.0
    if state.mode == "rays":
        canvas = _draw_rays(canvas, state, shake_x, shake_y, dim)
        draw = ImageDraw.Draw(canvas, "RGBA")
    elif state.phase != "outro":
        _draw_road(draw)

    _draw_ring(draw, state, shake_x, shake_y, dim)

    if state.phase != "outro":
        for pickup in state.pickups:
            _draw_pickup(draw, pickup)
        for beam in state.beams:
            draw.line((beam.x1, beam.y1, beam.x2, beam.y2), fill=_hex(beam.color) + (220,), width=7)
        for index, fighter in enumerate(state.fighters):
            if not fighter.body.alive:
                continue
            x = fighter.body.x + shake_x
            y = fighter.body.y + shake_y
            diameter = int(fighter.body.radius * 2)
            _paste_avatar(canvas, avatars[index], x, y, diameter, fighter.border, border=4)
            hp = str(max(0, int(round(fighter.hp))))
            font = _font(26)
            bbox = draw.textbbox((0, 0), hp, font=font)
            draw.text((x - (bbox[2] - bbox[0]) / 2, y + fighter.body.radius + 6), hp, fill="white", font=font)

    for wave in state.shockwaves:
        rgb = _hex(wave.color)
        draw.ellipse((wave.x - wave.radius, wave.y - wave.radius, wave.x + wave.radius, wave.y + wave.radius), outline=rgb + (170,), width=5)
    for particle in state.particles:
        r = max(2, int(particle.size * max(0.3, particle.life)))
        draw.ellipse((particle.x - r, particle.y - r, particle.x + r, particle.y + r), fill=_hex(particle.color) + (220,))

    if state.phase == "outro" and state.winner is not None:
        _draw_winner(canvas, state, avatars)
    else:
        _draw_bottom_row(canvas, state, avatars, fade=1.0)
    _draw_hud(canvas, state)
    return canvas


def _draw_hud(canvas: Image.Image, state: BattleState) -> None:
    draw = ImageDraw.Draw(canvas, "RGBA")
    title_font = _fit_font(draw, state.title, 900, 48)
    draw.text((WIDTH / 2, 230), state.title, fill="white", font=title_font, anchor="mt")
    left = sum(1 for fighter in state.fighters if fighter.body.alive)
    remain = max(0, int(math.ceil(state.planned_end - state.time)))
    counter = f"{left} LEFT  •  0:{remain:02d}"
    counter_color = (255, 64, 64) if remain <= 5 and state.phase != "outro" else (255, 255, 255)
    draw.text((WIDTH / 2, 292), counter, fill=counter_color, font=_font(28), anchor="mt")


def _draw_ring(draw, state, shake_x, shake_y, dim: float) -> None:
    radius = state.world.radius if state.mode == "rays" else ARENA_R
    alpha = int(255 * dim)
    box = (ARENA_CX - radius + shake_x, ARENA_CY - radius + shake_y, ARENA_CX + radius + shake_x, ARENA_CY + radius + shake_y)
    draw.ellipse(box, outline=(180, 220, 255, int(70 * dim)), width=16)
    draw.ellipse(box, outline=(255, 255, 255, alpha), width=4)


def _draw_intro(canvas, draw, state, avatars) -> None:
    colors = [fighter.color for fighter in state.fighters]
    box = (ARENA_CX - ARENA_R, ARENA_CY - ARENA_R, ARENA_CX + ARENA_R, ARENA_CY + ARENA_R)
    slice_angle = 360 / max(1, len(colors))
    for index, color in enumerate(colors):
        draw.pieslice(box, -90 + index * slice_angle, -90 + (index + 1) * slice_angle, fill=color)
    _draw_ring(draw, state, 0, 0, 1.0)
    for index, fighter in enumerate(state.fighters):
        _paste_avatar(canvas, avatars[index], fighter.body.x, fighter.body.y, 64, "#111111", border=3)
    label = str(state.countdown)
    draw.text((ARENA_CX, ARENA_CY), label, fill=(255, 214, 40), font=_font(120), anchor="mm")
    _draw_bottom_row(canvas, state, avatars, fade=1.0)


def _draw_rays(canvas: Image.Image, state: BattleState, shake_x: int, shake_y: int, dim: float) -> Image.Image:
    overlay = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    glow = ImageDraw.Draw(overlay, "RGBA")
    for ray in state.rays:
        owner = state.fighters[ray.owner]
        if not owner.body.alive:
            continue
        b1, b2 = ray_base(ray, owner)
        rgb = _hex(owner.color)
        fade = ray.fade * (0.18 if dim < 1 else 1.0)
        apex = (ray.ix + shake_x, ray.iy + shake_y)
        glow.polygon([apex, (b1[0] + shake_x, b1[1] + shake_y), (b2[0] + shake_x, b2[1] + shake_y)], fill=rgb + (int(28 * fade),))
        steps = 12
        for step in range(steps + 1):
            t = step / steps
            tx = b1[0] + (b2[0] - b1[0]) * t + shake_x
            ty = b1[1] + (b2[1] - b1[1]) * t + shake_y
            glow.line([apex, (tx, ty)], fill=rgb + (int(55 * fade),), width=5)
            glow.line([apex, (tx, ty)], fill=rgb + (int(230 * fade),), width=2)
    return ImageChops.add(canvas.convert("RGBA"), overlay).convert("RGB")


def _draw_bottom_row(canvas, state: BattleState, avatars, fade: float) -> None:
    if fade <= 0.05:
        return
    draw = ImageDraw.Draw(canvas, "RGBA")
    count = len(state.fighters)
    usable = 900
    slot = usable / count
    y = 1250
    for index, fighter in enumerate(state.fighters):
        x = 90 + slot * index + slot / 2
        alive = fighter.body.alive
        _paste_avatar(canvas, avatars[index], x, y, 46, fighter.border, dim=not alive, border=3)
        label = "OUT" if not alive else str(max(0, int(round(fighter.hp))))
        color = (150, 150, 150) if not alive else _hex(fighter.color)
        draw.text((x, y + 40), label, fill=color + (int(255 * fade),), font=_font(22), anchor="mt")


def _draw_winner(canvas: Image.Image, state: BattleState, avatars) -> None:
    winner = state.fighters[state.winner]
    progress = min(1.0, max(0.0, (state.time - state.last_ko) / 0.7))
    x = winner.body.x + (ARENA_CX - winner.body.x) * progress
    y = winner.body.y + (ARENA_CY - winner.body.y) * progress
    diameter = int(64 + (300 - 64) * progress)
    _draw_bottom_row(canvas, state, avatars, fade=max(0.0, 1.0 - progress * 1.4))
    glow = ImageDraw.Draw(canvas, "RGBA")
    radius = diameter / 2
    glow.ellipse((x - radius - 16, y - radius - 16, x + radius + 16, y + radius + 16), outline=(255, 214, 40, 180), width=14)
    _paste_avatar(canvas, avatars[state.winner], x, y, diameter, "#FFD628", border=8)
    draw = ImageDraw.Draw(canvas, "RGBA")
    draw.text((ARENA_CX, 980), "WINNER!", fill=(255, 214, 40), font=_font(72), anchor="mm")
    name_font = _fit_font(draw, winner.name.upper(), 900, 52)
    draw.text((ARENA_CX, 1060), winner.name.upper(), fill=(255, 236, 140), font=name_font, anchor="mm")
    draw.text((ARENA_CX, 1120), f"{winner.rays_made} RAYS REMAINING", fill="white", font=_font(28), anchor="mm")
    draw.text((ARENA_CX, 1400), "COMMENT YOUR FAVORITE", fill=(255, 70, 120), font=_font(34), anchor="mm")
    draw.polygon([(ARENA_CX - 14, 1440), (ARENA_CX + 14, 1440), (ARENA_CX, 1468)], fill=(255, 70, 120))


def _draw_duel_hud(draw, state) -> None:
    for index, fighter in enumerate(state.fighters[:2]):
        x = 70 if index == 0 else 560
        draw.text((x, 340), fighter.name.upper(), fill="white", font=_font(26))
        draw.rectangle((x, 376, x + 450, 410), outline="white", width=3)
        width = int(444 * max(0.0, fighter.hp) / max(fighter.max_hp, 1))
        draw.rectangle((x + 3, 379, x + 3 + width, 407), fill=fighter.color)


def _draw_road(draw) -> None:
    draw.polygon([(240, 430), (840, 430), (980, 1180), (100, 1180)], fill=(42, 42, 46, 255))
    draw.line((540, 450, 540, 1160), fill=(230, 210, 80, 220), width=8)


def _draw_pickup(draw, pickup) -> None:
    y = pickup.y - 24 * pickup.rise
    draw.ellipse((pickup.x - 22, y - 22, pickup.x + 22, y + 22), fill=(255, 210, 70, 230))
    draw.text((pickup.x, y), pickup.kind[:2].upper(), fill="black", font=_font(18), anchor="mm")
