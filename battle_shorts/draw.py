"""Draw one 1080x1920 battle frame with Pillow."""
from __future__ import annotations

import math

from PIL import Image, ImageDraw, ImageFont

from battle_shorts.config import HEIGHT, WIDTH
from battle_shorts.fonts import bold_font_path
from battle_shorts.physics import tangent_points
from battle_shorts.sim import ARENA_CX, ARENA_CY, ARENA_R, BattleState

FONT_LG = None
FONT_MD = None
FONT_SM = None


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
    return tuple(int(text[i : i + 2], 16) for i in (0, 2, 4))


def _paste_avatar(canvas: Image.Image, avatar: Image.Image, x: float, y: float, radius: int, color: str, dim: bool = False) -> None:
    sprite = avatar.resize((radius * 2, radius * 2), Image.Resampling.LANCZOS)
    if dim:
        sprite = Image.blend(sprite, Image.new("RGBA", sprite.size, (0, 0, 0, 180)), 0.55)
    canvas.paste(sprite, (int(x - radius), int(y - radius)), sprite)
    draw = ImageDraw.Draw(canvas)
    draw.ellipse((x - radius, y - radius, x + radius, y + radius), outline=color, width=6)


def draw_frame(state: BattleState, avatars: list[Image.Image]) -> Image.Image:
    canvas = Image.new("RGB", (WIDTH, HEIGHT), (0, 0, 0))
    draw = ImageDraw.Draw(canvas, "RGBA")
    font_lg, font_md, font_sm = _fonts()
    shake_x = int(math.sin(state.time * 40) * 10 * state.shake)
    shake_y = int(math.cos(state.time * 36) * 8 * state.shake)

    title = state.title
    bbox = draw.textbbox((0, 0), title, font=font_lg)
    draw.text(((WIDTH - (bbox[2] - bbox[0])) / 2, 70), title, fill="white", font=font_lg)
    left = sum(1 for fighter in state.fighters if fighter.body.alive)
    seconds = int(state.time)
    counter = f"{left} LEFT  •  0:{seconds:02d}"
    bbox = draw.textbbox((0, 0), counter, font=font_md)
    draw.text(((WIDTH - (bbox[2] - bbox[0])) / 2, 150), counter, fill=(230, 230, 230), font=font_md)

    if state.mode == "duel":
        _draw_hp_bars(draw, state, font_sm)

    if state.phase == "intro":
        _draw_wheel(draw, state)
        if state.time >= 1:
            label = str(max(1, 4 - int(state.time)))
            bbox = draw.textbbox((0, 0), label, font=font_lg)
            draw.text(((WIDTH - (bbox[2] - bbox[0])) / 2, ARENA_CY - 40), label, fill="white", font=font_lg)
        return canvas

    if state.phase == "outro" and state.winner is not None:
        winner = state.fighters[state.winner]
        pulse = 1.0 + 0.06 * math.sin(state.time * 8)
        radius = int(150 * pulse)
        glow = ImageDraw.Draw(canvas, "RGBA")
        glow.ellipse(
            (WIDTH / 2 - radius - 30, 820 - radius - 30, WIDTH / 2 + radius + 30, 820 + radius + 30),
            outline=_hex(winner.color) + (140,),
            width=16,
        )
        _paste_avatar(canvas, avatars[state.winner], WIDTH / 2, 820, radius, winner.color)
        text = f"WINNER! {winner.name.upper()}"
        bbox = draw.textbbox((0, 0), text, font=font_lg)
        draw.text(((WIDTH - (bbox[2] - bbox[0])) / 2, 1040), text, fill="white", font=font_lg)
        stat = f"{len(state.fighters)} FIGHTERS  •  {state.hits} HITS  •  {int(winner.hp)} HP LEFT"
        bbox = draw.textbbox((0, 0), stat, font=font_md)
        draw.text(((WIDTH - (bbox[2] - bbox[0])) / 2, 1130), stat, fill=(220, 220, 220), font=font_md)
        cta = "COMMENT YOUR FAVORITE"
        bbox = draw.textbbox((0, 0), cta, font=font_md)
        draw.text(((WIDTH - (bbox[2] - bbox[0])) / 2, 1680), cta, fill="white", font=font_md)
        cx = WIDTH / 2
        draw.polygon([(cx - 18, 1740), (cx + 18, 1740), (cx, 1772)], fill="white")
        return canvas

    draw.ellipse(
        (ARENA_CX - ARENA_R + shake_x, ARENA_CY - ARENA_R + shake_y, ARENA_CX + ARENA_R + shake_x, ARENA_CY + ARENA_R + shake_y),
        outline="white",
        width=10,
    )

    if state.mode == "rays":
        for ray in state.rays:
            owner = state.fighters[ray.owner]
            if not owner.body.alive:
                continue
            t1, t2 = tangent_points(owner.body.x, owner.body.y, owner.body.radius, ray.ix, ray.iy)
            color = _hex(owner.color) + (70,)
            draw.polygon([(ray.ix + shake_x, ray.iy + shake_y), (t1[0] + shake_x, t1[1] + shake_y), (t2[0] + shake_x, t2[1] + shake_y)], fill=color)

    for pickup in state.pickups:
        draw.ellipse((pickup.x - 22, pickup.y - 22, pickup.x + 22, pickup.y + 22), fill=(255, 220, 80, 220))
        draw.text((pickup.x - 16, pickup.y - 12), pickup.kind[:2].upper(), fill="black", font=font_sm)

    for index, fighter in enumerate(state.fighters):
        if not fighter.body.alive:
            continue
        _paste_avatar(
            canvas, avatars[index],
            fighter.body.x + shake_x, fighter.body.y + shake_y,
            int(fighter.body.radius), fighter.color,
        )
        hp = str(max(0, int(fighter.hp)))
        bbox = draw.textbbox((0, 0), hp, font=font_sm)
        draw.text((fighter.body.x - (bbox[2] - bbox[0]) / 2, fighter.body.y + fighter.body.radius + 8), hp, fill="white", font=font_sm)

    for particle in state.particles:
        r = max(2, int(8 * particle.life))
        draw.ellipse((particle.x - r, particle.y - r, particle.x + r, particle.y + r), fill=_hex(particle.color) + (200,))

    _draw_bottom_row(canvas, draw, state, avatars, font_sm)
    return canvas


def _draw_wheel(draw: ImageDraw.ImageDraw, state: BattleState) -> None:
    colors = [fighter.color for fighter in state.fighters]
    start = state.time * 180
    box = (ARENA_CX - 220, ARENA_CY - 220, ARENA_CX + 220, ARENA_CY + 220)
    slice_angle = 360 / max(1, len(colors))
    for index, color in enumerate(colors):
        draw.pieslice(box, start + index * slice_angle, start + (index + 1) * slice_angle, fill=color)


def _draw_hp_bars(draw: ImageDraw.ImageDraw, state: BattleState, font) -> None:
    for index, fighter in enumerate(state.fighters[:2]):
        x = 80 if index == 0 else 620
        draw.text((x, 210), fighter.name.upper(), fill="white", font=font)
        draw.rectangle((x, 250, x + 380, 278), outline="white", width=3)
        width = int(374 * max(0.0, fighter.hp) / fighter.max_hp)
        draw.rectangle((x + 3, 253, x + 3 + width, 275), fill=fighter.color)


def _draw_bottom_row(canvas, draw, state: BattleState, avatars, font) -> None:
    count = len(state.fighters)
    slot = WIDTH / count
    y = 1720
    for index, fighter in enumerate(state.fighters):
        x = slot * index + slot / 2
        alive = fighter.body.alive
        _paste_avatar(canvas, avatars[index], x, y, 36, fighter.color, dim=not alive)
        label = "OUT" if not alive else str(max(0, int(fighter.hp)))
        bbox = draw.textbbox((0, 0), label, font=font)
        draw.text((x - (bbox[2] - bbox[0]) / 2, y + 44), label, fill=(180, 180, 180) if not alive else "white", font=font)
