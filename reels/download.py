"""Mualliflik huquqi ruxsat etilgan manbalardan video yuklash."""
import ipaddress
import socket
from pathlib import Path
from urllib.parse import urlparse

from yt_dlp import YoutubeDL


MAX_DOWNLOAD_BYTES = 2 * 1024 * 1024 * 1024


def validate_source_url(url: str) -> str:
    value = (url or "").strip()
    parsed = urlparse(value)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("Havola http yoki https bilan boshlanishi kerak.")
    if parsed.username or parsed.password:
        raise ValueError("Login yoki parol kiritilgan havolalar qabul qilinmaydi.")
    if parsed.port and parsed.port not in {80, 443}:
        raise ValueError("Faqat standart http/https portlari ruxsat etiladi.")
    host = parsed.hostname.lower().rstrip(".")
    if host in {"localhost", "localhost.localdomain"}:
        raise ValueError("Mahalliy manzillardan video yuklab bo'lmaydi.")
    try:
        address = ipaddress.ip_address(host)
        if not address.is_global:
            raise ValueError("Ichki yoki maxsus IP manzillardan yuklab bo'lmaydi.")
    except ValueError as exc:
        if "IP manzillardan" in str(exc):
            raise
    try:
        for item in socket.getaddrinfo(host, None):
            address = ipaddress.ip_address(item[4][0])
            if not address.is_global:
                raise ValueError("Havola ommaviy internet manziliga tegishli bo'lishi kerak.")
    except socket.gaierror as exc:
        raise ValueError("Havola manzili topilmadi.") from exc
    return value


def download_authorized_video(url: str, output_dir: str) -> Path:
    """Bitta videoni, playlist emas, 2 GB chegarasida yuklaydi."""
    safe_url = validate_source_url(url)
    folder = Path(output_dir)
    folder.mkdir(parents=True, exist_ok=True)
    options = {
        "outtmpl": str(folder / "source.%(ext)s"),
        "format": "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
        "merge_output_format": "mp4",
        "max_filesize": MAX_DOWNLOAD_BYTES,
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "retries": 3,
        "fragment_retries": 3,
        "socket_timeout": 30,
        "restrictfilenames": True,
    }
    with YoutubeDL(options) as ydl:
        info = ydl.extract_info(safe_url, download=True)
        estimated_size = info.get("filesize") or info.get("filesize_approx")
        if estimated_size and estimated_size > MAX_DOWNLOAD_BYTES:
            raise ValueError("Video 2 GB limitdan katta.")
        downloaded = Path(ydl.prepare_filename(info))
        if not downloaded.exists():
            preferred = folder / "source.mp4"
            candidates = [
                p for p in folder.glob("source.*")
                if p.suffix.lower() in {".mp4", ".mkv", ".webm", ".mov"}
                and not p.name.endswith((".part", ".ytdl"))
            ]
            if preferred.exists():
                downloaded = preferred
            elif candidates:
                downloaded = max(candidates, key=lambda path: path.stat().st_size)
            else:
                raise RuntimeError("Yuklangan video fayli topilmadi.")
    if downloaded.stat().st_size > MAX_DOWNLOAD_BYTES:
        downloaded.unlink(missing_ok=True)
        raise ValueError("Video 2 GB limitdan katta.")
    return downloaded
