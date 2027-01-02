"""Wikipedia MediaWiki API orqali film syujetini olish. Kalit kerak emas."""
from __future__ import annotations

import json
import logging
import re
import urllib.parse
import urllib.request

log = logging.getLogger("reels.wikipedia")

WIKIS = ("uz", "en", "ru")
PLOT_HEADINGS = {
    "plot", "plot summary", "synopsis", "syujet", "syujeti", "сюжет", "сюжет фильма",
}
USER_AGENT = "kino-bot/1.0 (commentary reels; plot lookup)"


def extract_year(title: str) -> str:
    match = re.search(r"\b((?:19|20)\d{2})\b", str(title or ""))
    return match.group(1) if match else ""


def clean_title(title: str) -> str:
    text = re.sub(r"\b((?:19|20)\d{2})\b", " ", str(title or ""))
    return re.sub(r"\s+", " ", text).strip(" -–—")


def extract_plot_section(wikitext: str) -> str:
    text = str(wikitext or "")
    matches = list(re.finditer(r"^==+\s*(.+?)\s*==+\s*$", text, flags=re.MULTILINE))
    for index, match in enumerate(matches):
        heading = re.sub(r"\[\[|\]\]", "", match.group(1)).strip().lower()
        if heading not in PLOT_HEADINGS and not any(heading.startswith(item) for item in PLOT_HEADINGS):
            continue
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        body = text[start:end]
        body = re.sub(r"\{\{[^}]+\}\}", " ", body)
        body = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]+)\]\]", r"\1", body)
        body = re.sub(r"'{2,}", "", body)
        body = re.sub(r"<[^>]+>", " ", body)
        body = re.sub(r"\s+", " ", body).strip()
        if len(body) >= 80:
            return body[:6000]
    return ""


def _get_json(url: str, opener=None) -> dict:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    fetch = opener or urllib.request.urlopen
    with fetch(request, timeout=20) as response:
        return json.loads(response.read().decode("utf-8"))


def _search_title(lang: str, query: str, opener=None) -> str:
    params = urllib.parse.urlencode({
        "action": "query", "list": "search", "srsearch": query,
        "srlimit": 5, "format": "json", "utf8": 1,
    })
    data = _get_json(f"https://{lang}.wikipedia.org/w/api.php?{params}", opener)
    hits = ((data.get("query") or {}).get("search") or [])
    return str(hits[0].get("title") or "") if hits else ""


def _page_wikitext(lang: str, page: str, opener=None) -> str:
    params = urllib.parse.urlencode({
        "action": "parse", "page": page, "prop": "wikitext",
        "format": "json", "utf8": 1,
    })
    data = _get_json(f"https://{lang}.wikipedia.org/w/api.php?{params}", opener)
    wikitext = ((data.get("parse") or {}).get("wikitext") or {})
    if isinstance(wikitext, dict):
        return str(wikitext.get("*") or "")
    return str(wikitext or "")


def fetch_plot_synopsis(title: str, year: str = "", opener=None) -> dict:
    query_title = clean_title(title)
    year = year or extract_year(title)
    if not query_title:
        return {}
    search = f"{query_title} {year} film".strip()
    for lang in WIKIS:
        try:
            page = _search_title(lang, search, opener) or _search_title(lang, query_title, opener)
            if not page:
                continue
            plot = extract_plot_section(_page_wikitext(lang, page, opener))
            if plot:
                return {"lang": lang, "page": page, "plot": plot, "year": year}
        except Exception as exc:
            log.warning("Wikipedia %s qidiruvi ishlamadi: %s", lang, exc)
    return {}
