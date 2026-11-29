from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Конфигурация бота. Переменные: BOT_MAX_TOKEN, BACKEND_URL, SERVICE_TOKEN."""

    model_config = SettingsConfigDict(
        # Локально можно положить .env рядом или использовать корневой .env монорепо.
        env_file=(".env", "../../.env"),
        extra="ignore",
    )

    bot_max_token: str = ""
    backend_url: str = "http://localhost:8000"
    service_token: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()
