"""Vercel entrypoint for the Django API (ADR-0016). The repository root is the service root, so the shared packages
(`zariya_common`, `pipelines`, `ai`) are installed from pyproject.toml; the Django project itself lives in
backend/django_core and is put on the import path here."""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "backend" / "django_core"))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

from django.core.wsgi import get_wsgi_application

application = get_wsgi_application()
app = application
