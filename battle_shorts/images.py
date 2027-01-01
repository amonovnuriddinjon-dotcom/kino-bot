"""Fetch and cache circular avatars from Wikipedia, Commons, favicons, or flags."""
from __future__ import annotations

import hashlib
import io
import json
import logging
import math
import re
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFont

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


def _wiki_logo(title: str) -> str | None:
    """Prefer the logo listed in the article infobox over a building or product photo."""
    query = urllib.parse.urlencode({
        "action": "parse", "format": "json", "page": title,
        "prop": "wikitext", "section": 0, "redirects": 1,
    })
    try:
        data = json.loads(_get("https://en.wikipedia.org/w/api.php?" + query).decode("utf-8"))
        text = data.get("parse", {}).get("wikitext", {}).get("*", "")
    except Exception as exc:
        log.warning("Logo olinmadi (%s): %s", title, exc)
        return None
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    for field in ("logo", "club_logo", "team_logo", "crest", "logo_image"):
        for match in re.finditer(r"\|\s*" + field + r"\s*=([^\n]*)", text, flags=re.I):
            value = match.group(1).strip()
            value = re.sub(r"^\[\[\s*(?:File|Image)\s*:\s*", "", value, flags=re.I)
            found = re.match(r"([^\[\]{}|<>]+?\.(?:svg|png|jpe?g|webp|gif))(?=$|[\s|\]<])", value, flags=re.I)
            if found:
                filename = found.group(1).strip()
                return "https://en.wikipedia.org/wiki/Special:FilePath/" + urllib.parse.quote(filename, safe="") + "?width=640"
    return None


def _favicon(title: str) -> str:
    host = title.lower().replace(" ", "") + ".com"
    return f"https://www.google.com/s2/favicons?domain={urllib.parse.quote(host)}&sz=128"


def _flag_url(code: str) -> str:
    return f"https://flagcdn.com/w320/{code.lower()}.png"


def _circle_crop(image: Image.Image, size: int, kind: str = "people") -> Image.Image:
    image = image.convert("RGBA")
    width, height = image.size
    if kind == "brand":
        bbox = image.getchannel("A").getbbox()
        if bbox:
            image = image.crop(bbox)
        pixels = np.asarray(image)
        visible = pixels[:, :, 3] > 128
        background = (255, 255, 255, 255)
        if visible.any():
            rgb = pixels[:, :, :3][visible].astype(float)
            luminance = rgb @ np.array([0.2126, 0.7152, 0.0722])
            if np.median(luminance) > 220:
                background = (25, 25, 25, 255)
        width, height = image.size
        scale = size * 0.9 / math.hypot(width, height)
        resized = image.resize((max(1, round(width * scale)), max(1, round(height * scale))), Image.Resampling.LANCZOS)
        result = Image.new("RGBA", (size, size), background)
        result.alpha_composite(resized, ((size - resized.width) // 2, (size - resized.height) // 2))
    else:
        side = min(width, height)
        left = (width - side) // 2
        top = (height - side) // 2
        if kind == "people" and height > width:
            # Portrait photos usually place the face near the top.
            top = 0
        cropped = image.crop((left, top, left + side, top + side)).resize((size, size), Image.Resampling.LANCZOS)
        result = Image.new("RGBA", (size, size), (25, 25, 25, 255))
        result.alpha_composite(cropped)
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, size - 1, size - 1), fill=255)
    result.putalpha(ImageChops.multiply(result.getchannel("A"), mask))
    return result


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
    key = f"v2:{kind}:{entry.get('image')}:{entry.get('name')}:{size}"
    cached = _cache_path(key)
    if cached.exists():
        return Image.open(cached).convert("RGBA")

    def candidates():
        if kind == "flag":
            yield _flag_url(str(entry["image"]))
            return
        if kind == "brand":
            logo = _wiki_logo(str(entry["image"]))
            if logo:
                yield logo
        url = _wiki_thumb(str(entry["image"]))
        if url:
            yield url
        if kind == "brand":
            yield _favicon(str(entry["name"]))

    for url in candidates():
        try:
            raw = _get(url)
            avatar = _circle_crop(Image.open(io.BytesIO(raw)), size, kind)
            avatar.save(cached)
            return avatar
        except Exception as exc:
            log.warning("Rasm olinmadi (%s): %s", entry.get("name"), exc)
    # Do not cache temporary failures; retry the download on the next render.
    return _initials_avatar(str(entry["name"]), str(entry["color"]), size)
