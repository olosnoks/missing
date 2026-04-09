from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urljoin


def _get_env(name: str, default: str | None = None) -> str:
    value = os.getenv(name, default)
    if value is None:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value


def _get_int(name: str, default: int) -> int:
    return int(os.getenv(name, str(default)))


def _get_float(name: str, default: float) -> float:
    return float(os.getenv(name, str(default)))


@dataclass(frozen=True)
class Settings:
    base_url: str
    list_path: str
    list_url: str
    db_path: Path
    log_dir: Path
    request_timeout: int
    max_retries: int
    backoff_base: float
    list_rate_limit: int
    detail_rate_limit: int
    concurrency: int
    user_agent: str

    @classmethod
    def from_env(cls) -> "Settings":
        base_url = _get_env("BASE_URL")
        list_path = _get_env("LIST_PATH", "/missing-persons-search")
        db_path = Path(_get_env("DB_PATH", "/app/data/missinginms.sqlite3"))
        log_dir = Path(_get_env("LOG_DIR", "/app/logs"))

        db_path.parent.mkdir(parents=True, exist_ok=True)
        log_dir.mkdir(parents=True, exist_ok=True)

        return cls(
            base_url=base_url.rstrip("/"),
            list_path=list_path,
            list_url=urljoin(base_url.rstrip("/") + "/", list_path.lstrip("/")),
            db_path=db_path,
            log_dir=log_dir,
            request_timeout=_get_int("REQUEST_TIMEOUT", 30),
            max_retries=_get_int("MAX_RETRIES", 4),
            backoff_base=_get_float("BACKOFF_BASE", 1.5),
            list_rate_limit=_get_int("LIST_RATE_LIMIT", 5),
            detail_rate_limit=_get_int("DETAIL_RATE_LIMIT", 5),
            concurrency=_get_int("CONCURRENCY", 10),
            user_agent=_get_env("USER_AGENT"),
        )


def get_settings() -> Settings:
    return Settings.from_env()