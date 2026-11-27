"""Project-wide settings read from environment variables (and `.env` when present).

Only values needed by the data pipeline live here for now; services add their own
settings modules later. Paths default to the repository layout so notebooks and
scripts work without any configuration.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

# packages/zariya_common/config/settings.py -> repo root is 3 levels above `zariya_common`
REPO_ROOT = Path(__file__).resolve().parents[3]


def _path(env_name: str, default: Path) -> Path:
    raw = os.environ.get(env_name)
    if not raw:
        return default
    p = Path(raw)
    return p if p.is_absolute() else (REPO_ROOT / p).resolve()


@dataclass(frozen=True)
class Settings:
    repo_root: Path
    data_dir: Path
    raw_dir: Path
    artifacts_dir: Path
    timezone: str
    user_agent: str
    request_timeout_seconds: float
    max_retries: int
    min_seconds_between_requests: float


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Load settings once. `.env` values never override variables already set in the OS."""
    load_dotenv(REPO_ROOT / ".env", override=False)
    data_dir = _path("ZARIYA_DATA_DIR", REPO_ROOT / "data")
    return Settings(
        repo_root=REPO_ROOT,
        data_dir=data_dir,
        raw_dir=_path("ZARIYA_RAW_DIR", data_dir / "raw"),
        artifacts_dir=_path("ZARIYA_ARTIFACTS_DIR", REPO_ROOT / "artifacts"),
        timezone=os.environ.get("ZARIYA_TIMEZONE", "Asia/Karachi"),
        user_agent=os.environ.get("INGESTION_USER_AGENT", "ZariyaBot/0.1 (research prototype)"),
        request_timeout_seconds=float(os.environ.get("INGESTION_REQUEST_TIMEOUT_SECONDS", "60")),
        max_retries=int(os.environ.get("INGESTION_MAX_RETRIES", "3")),
        min_seconds_between_requests=float(os.environ.get("INGESTION_MIN_SECONDS_BETWEEN_REQUESTS", "5")),
    )
