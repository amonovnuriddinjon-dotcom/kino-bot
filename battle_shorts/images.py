"""Fetch and cache circular avatars from Wikipedia, Commons, favicons, or flags."""
from __future__ import annotations

import hashlib
import io
import json
import logging
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from battle_shorts.config import CACHE_DIR, USER_AGENT
from battle_shorts.fonts import bold_font_path

log = logging.getLogger("battle_shorts.images")


def _get(url: str, timeout: int = 20) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


def _cache_path(key: str) -> Path:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha1(key.encode("utf-8")).hexdigest()[:20]
    return CACHE_DIR / f"{digest}.png"


def _wiki_thumb(title: str) -> str | None:
    slug = urllib.parse.quote(title.replace(" ", "_"), safe="")
    url = f"https://en.wikipedia.org/api/rest_v1/page/summary/{slug}"
    try:
        data = json.loads(_get(url).decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, ValueError, json.JSONDecodeError):
        return None
    thumb = (data.get("thumbnail") or {}).get("source") or (data.get("originalimage") or {}).get("source")
    return thumb


def _favicon(title: str) -> str:
    host = title.lower().replace(" ", "") + ".com"
    return f"https://www.google.com/s2/favicons?domain={urllib.parse.quote(host)}&sz=128"


def _flag_url(code: str) -> str:
    return f"https://flagcdn.com/w320/{code.lower()}.png"


def _circle_crop(image: Image.Image, size: int) -> Image.Image:
    image = image.convert("RGBA")
    width, height = image.size
    side = min(width, height)
    left = (width - side) // 2
    top = (height - side) // 2
    image = image.crop((left, top, left + side, top + side)).resize((size, size), Image.Resampling.LANCZOS)
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, size - 1, size - 1), fill=255)
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    out.paste(image, (0, 0), mask)
    return out


def _initials_avatar(name: str, color: str, size: int) -> Image.Image:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.ellipse((0, 0, size - 1, size - 1), fill=color)
    initials = "".join(part[0] for part in name.replace("-", " ").split()[:2]).upper() or "?"
    font = ImageFont.truetype(bold_font_path(), max(18, size // 3))
    bbox = draw.textbbox((0, 0), initials, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    draw.text(((size - tw) / 2, (size - th) / 2 - 4), initials, fill="white", font=font)
    return img


def load_avatar(entry: dict, kind: str, size: int = 160) -> Image.Image:
    key = f"{kind}:{entry.get('image')}:{entry.get('name')}:{size}"
    cached = _cache_path(key)
    if cached.exists():
        return Image.open(cached).convert("RGBA")
    url = None
    try:
        if kind == "flag":
            url = _flag_url(str(entry["image"]))
        else:
            url = _wiki_thumb(str(entry["image"]))
            if not url and kind == "brand":
                url = _favicon(str(entry["name"]))
        if url:
            raw = _get(url)
            avatar = _circle_crop(Image.open(io.BytesIO(raw)), size)
            avatar.save(cached)
            return avatar
    except Exception as exc:
        log.warning("Rasm olinmadi (%s): %s", entry.get("name"), exc)
    avatar = _initials_avatar(str(entry["name"]), str(entry["color"]), size)
    avatar.save(cached)
    return avatar
