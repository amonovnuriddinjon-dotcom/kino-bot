from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Ilovaning barcha maxfiy va muhitga bog'liq sozlamalari."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    bot_token: str = Field(min_length=1)
    database_url: str = Field(min_length=1)
    admin_ids: str = Field(min_length=1)

    admin_username: str = ""
    card_number: str = ""
    card_holder: str = ""
    post_channel_id: int | None = None
    storage_channel_id: int | None = None
    redis_url: str = ""

    api_id: int | None = None
    api_hash: str = ""
    deepseek_api_key: str = ""
    deepseek_model: str = "deepseek-chat"
    groq_api_key: str = ""
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_fallback_models: str = "gemini-2.5-flash-lite,gemini-2.0-flash"
    deepseek_fallback_models: str = ""
    reels_auto_approve: bool = True
    reels_subtitles: bool = True
    reels_crop_ratio: str = "4:3"
    reels_story_part_minutes: float = 40.0
    reels_deepseek_polish: bool = True
    reels_min_words: int = 90
    reels_max_words: int = 320
    reels_chunk_minutes: float = 12.0
    reels_tts_engine: str = "gemini"
    gemini_tts_model: str = "gemini-3.8-flash-tts"
    gemini_tts_fallback_model: str = "gemini-3.8-flash-lite-tts"
    gemini_tts_voice: str = "Charon"
    reels_layout: str = "letterbox"
    reels_original_audio_volume: float = 0.05
    reels_bgm_volume: float = 0.12
    reels_bgm: str = "on"
    reels_watermark_removal: str = "on"
    reels_hook_seconds: float = 2.5

    @field_validator("reels_auto_approve", "reels_subtitles", "reels_deepseek_polish", mode="before")
    @classmethod
    def parse_reels_flags(cls, value):
        if value is None or value == "":
            return True
        if isinstance(value, str):
            lowered = value.strip().lower()
            if lowered in {"1", "true", "yes", "on"}:
                return True
            if lowered in {"0", "false", "no", "off"}:
                return False
        return value

    @field_validator("admin_ids")
    @classmethod
    def validate_admin_ids(cls, value: str) -> str:
        ids = [item.strip() for item in value.split(",") if item.strip()]
        if not ids:
            raise ValueError("ADMIN_IDS kamida bitta Telegram ID bo'lishi kerak")
        if any(not item.isdecimal() or int(item) <= 0 for item in ids):
            raise ValueError("ADMIN_IDS faqat musbat sonlardan iborat bo'lishi kerak")
        return ",".join(ids)

    @field_validator("bot_token", "database_url")
    @classmethod
    def validate_required_strings(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Qiymat bo'sh bo'lishi mumkin emas")
        return value

    @property
    def admins(self) -> set[int]:
        """ADMIN_IDS qiymatini admin Telegram ID'lari to'plamiga aylantiradi."""
        return {int(item) for item in self.admin_ids.split(",")}

    @property
    def db_url(self) -> str:
        """Railway PostgreSQL URL'ini asyncpg drayveriga moslaydi."""
        for prefix in ("postgresql://", "postgres://"):
            if self.database_url.startswith(prefix):
                return "postgresql+asyncpg://" + self.database_url[len(prefix):]
        return self.database_url


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
