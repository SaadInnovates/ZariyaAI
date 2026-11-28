"""Copy local raw-zone payloads (data/raw) to object storage and point RawFetch rows at them.

Usage (repo root, with RAW_S3_* set and POSTGRES_* pointing at the target database):
    uv run python backend/django_core/manage.py migrate_raw_to_s3 [--workers 8] [--dry-run]

Idempotent: already-copied payloads are skipped; each copy is verified by SHA-256; original metadata is kept.
"""

from concurrent.futures import ThreadPoolExecutor, as_completed

from django.core.management.base import BaseCommand, CommandError

from apps.sources.models import RawFetch
from pipelines.ingestion.raw_store import RawStore, S3RawStore


class Command(BaseCommand):
    help = "Upload local raw payloads to S3-compatible storage and update RawFetch.file_path."

    def add_arguments(self, parser):
        parser.add_argument("--workers", type=int, default=8)
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args, workers, dry_run, **opts):
        local, s3 = RawStore(), S3RawStore.from_env()
        todo = list(RawFetch.objects.exclude(file_path__startswith="s3://").select_related("source"))
        self.stdout.write(f"{len(todo)} RawFetch rows still point at local files")
        if dry_run or not todo:
            return

        def copy(rf):
            rec = local.find_by_hash(rf.source.code, rf.sha256)
            if rec is None:
                return rf.pk, None, "local file not found"
            new = s3.copy_record(rec, local.read_bytes(rec))
            return rf.pk, new.uri, None

        done = missing = 0
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = [pool.submit(copy, rf) for rf in todo]
            for i, fut in enumerate(as_completed(futures), 1):
                pk, uri, err = fut.result()
                if err:
                    missing += 1
                    self.stderr.write(f"RawFetch {pk}: {err}")
                else:
                    RawFetch.objects.filter(pk=pk).update(file_path=uri)
                    done += 1
                if i % 250 == 0:
                    self.stdout.write(f"  {i}/{len(todo)} processed")
        self.stdout.write(f"copied/linked {done}, missing {missing}")
        if missing:
            raise CommandError(f"{missing} payloads could not be found locally")
