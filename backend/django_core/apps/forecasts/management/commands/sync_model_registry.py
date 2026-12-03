"""Mirror the file model registry (artifacts/models, or ZARIYA_MODEL_DIR) into ModelVersion rows.

    uv run python backend/django_core/manage.py sync_model_registry

Production is taken ONLY from production.json, which `pipelines.forecasting.registry.promote` writes after the gate
(rule 8). This command never promotes anything itself.
"""

from pathlib import Path

from django.core.management.base import BaseCommand

from apps.forecasts.services import model_root, sync_model_registry


class Command(BaseCommand):
    help = "Mirror artifacts/models/*/*/metadata.json and production.json into the ModelVersion table."

    def add_arguments(self, parser):
        parser.add_argument("--root", type=Path, help="registry folder (default: ZARIYA_MODEL_DIR or artifacts/models)")

    def handle(self, *args, root, **opts):
        out = sync_model_registry(root or model_root())
        self.stdout.write(f"models={out['models']} production={out['production'] or 'none'} archived={out['archived']}")
