"""Bold sans fonts for titles and HUD."""
from pathlib import Path

CANDIDATES = (
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
)


def bold_font_path() -> str:
    for path in CANDIDATES:
        if Path(path).exists():
            return path
    return CANDIDATES[-1]
