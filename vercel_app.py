"""Vercel entrypoint for the Django API (ADR-0016). The repository root is the service root, so the shared packages
(`zariya_common`, `pipelines`, `ai`) are installed from pyproject.toml; the Django project itself lives in
backend/django_core and is put on the import path here."""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
# Vercel installs the project in editable mode at build time, but the function runs from another folder, so the
# editable paths do not resolve there (first deploy 2026-12-13: "No module named 'zariya_common'"). Put the
# source folders on the path directly: repo root (`pipelines`, `ai`), `packages` (`zariya_common`), Django.
for folder in (ROOT, ROOT / "packages", ROOT / "backend" / "django_core"):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

from django.core.wsgi import get_wsgi_application

application = get_wsgi_application()
app = application
