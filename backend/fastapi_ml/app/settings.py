"""FastAPI ML service settings, from environment variables (and `.env` at the repo root when present)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

from zariya_common.config.settings import REPO_ROOT, get_settings


@dataclass(frozen=True)
class MLSettings:
    model_dir: Path
    internal_token: str          # shared secret with Django; empty = auth disabled (dev only, logged loudly)
    cache_seconds: int           # ML_CACHE_SECONDS: how long the weekly panel read from the DB is reused
    db: dict


def load_settings() -> MLSettings:
    load_dotenv(REPO_ROOT / ".env", override=False)
    raw = os.environ.get("ZARIYA_MODEL_DIR")
    model_dir = Path(raw) if raw else get_settings().artifacts_dir / "models"
    if not model_dir.is_absolute():
        model_dir = (REPO_ROOT / model_dir).resolve()
    # read-only role (deployment/supabase/readonly_role.sql), used once the owner has created it and set
    # POSTGRES_ML_READONLY_ENABLED=true; until then the main credentials are used (dev only)
    ro_user = os.environ.get("POSTGRES_ML_READONLY_USER", "")
    ro_pass = os.environ.get("POSTGRES_ML_READONLY_PASSWORD", "")
    use_ro = os.environ.get("POSTGRES_ML_READONLY_ENABLED", "").lower() == "true" and bool(ro_user and ro_pass)
    db = {"host": os.environ.get("POSTGRES_HOST", "127.0.0.1"),
          "port": os.environ.get("POSTGRES_PORT", "5432"),
          "dbname": os.environ.get("POSTGRES_DB", "zariya"),
          "user": ro_user if use_ro else os.environ.get("POSTGRES_USER", "zariya"),
          "password": ro_pass if use_ro else os.environ.get("POSTGRES_PASSWORD", ""),
          "connect_timeout": 10}
    if os.environ.get("POSTGRES_SSLMODE"):
        db["sslmode"] = os.environ["POSTGRES_SSLMODE"]
    return MLSettings(model_dir, os.environ.get("FASTAPI_ML_INTERNAL_TOKEN", ""),
                      int(os.environ.get("ML_CACHE_SECONDS", "600")), db)
