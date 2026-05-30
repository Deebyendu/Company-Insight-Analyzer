from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from dotenv import load_dotenv

load_dotenv()


def _bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "y", "on"}


def _int(value: str | None, default: int) -> int:
    try:
        return int(value) if value is not None and value.strip() != "" else default
    except Exception:
        return default


def _csv(value: str | None) -> list[str]:
    if not value:
        return []
    return [item.strip() for item in value.split(",") if item.strip()]


@dataclass(frozen=True)
class Settings:
    groq_api_key: str = os.getenv("GROQ_API_KEY", "")
    groq_model: str = os.getenv("GROQ_MODEL", "llama-3.1-8b-instant")
    enable_llm: bool = _bool(os.getenv("ENABLE_LLM"), False)

    use_playwright: bool = _bool(os.getenv("USE_PLAYWRIGHT"), False)
    request_timeout: int = _int(os.getenv("REQUEST_TIMEOUT"), 15)
    max_pages: int = _int(os.getenv("MAX_PAGES"), 5)
    max_chars: int = _int(os.getenv("MAX_CHARS"), 12000)

    api_base_url: str = os.getenv("API_BASE_URL", "http://127.0.0.1:8000")
    cors_origins: list[str] = tuple(_csv(os.getenv("CORS_ORIGINS"))) or (
        "http://localhost:8501",
        "http://127.0.0.1:8501",
    )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
