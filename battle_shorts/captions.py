"""YouTube/Telegram caption builder."""
from __future__ import annotations


UZ_LINES = {
    "footballers": "Sevimli futbolchingizni izohda yozing.",
    "cars": "Qaysi mashina brendi g'olib bo'lishini izohda yozing.",
    "phones": "Qaysi telefon brendini tanlaysiz?",
    "sportswear": "Nike yoki Adidas — sizniki qaysi?",
    "fastfood": "Sevimli fast food brendingizni yozing.",
    "clubs": "Sevimli klubingizni izohda qoldiring.",
    "nations": "Qaysi terma jamoa g'olib bo'ladi?",
    "drinks": "Qaysi ichimlik brendi yutadi?",
}


def build_caption(title: str, pack: dict, mode: str, names: list[str]) -> dict:
    uz = UZ_LINES.get(pack["id"], "Sevimli tanlovingizni izohda yozing.")
    description = (
        f"{title} {len(names)} contenders enter, one leaves. "
        f"Watch the battle and comment your favorite. {uz}"
    )
    tags = ["#shorts", "#battle", "#simulation"]
    for tag in pack.get("hashtags") or []:
        if tag not in tags:
            tags.append(tag)
    if mode == "duel" and "#1v1" not in tags:
        tags.append("#1v1")
    tags = tags[:15]
    while len(tags) < 8:
        extra = f"#{pack['id']}"
        if extra not in tags:
            tags.append(extra)
        else:
            tags.append("#whowins")
            break
    caption = (
        f"[BATTLE SHORTS] {title}\n\n"
        f"{description}\n\n"
        f"{' '.join(tags)}"
    )
    return {
        "title": title,
        "description": description,
        "hashtags": tags,
        "caption": caption,
        "uzbek": uz,
    }
