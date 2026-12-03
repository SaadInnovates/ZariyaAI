"""Test settings: never run the test suite against the real (cloud) database.

TEST_DATABASE=sqlite (default)  -> fast, offline SQLite in memory
TEST_DATABASE=postgres          -> PostgreSQL from POSTGRES_* (used by CI with a throw-away service container)
"""

import os

from config.settings import *  # noqa: F401,F403
from config.settings import BASE_DIR

if os.environ.get("TEST_DATABASE", "sqlite") != "postgres":
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "test.sqlite3"}}

# No request throttling in tests (many API calls in one process).
REST_FRAMEWORK = {**REST_FRAMEWORK, "DEFAULT_THROTTLE_CLASSES": []}  # noqa: F405

# Tests never call a real ML service (the client is mocked); an unroutable URL makes accidental calls fail fast.
ML_SERVICE_URL = "http://ml-service.invalid"
ML_INTERNAL_TOKEN = "test-token"
