"""Register raw-zone payloads (pipelines.ingestion.raw_store.RawRecord) in the database."""

from __future__ import annotations

from datetime import date, datetime

from django.conf import settings

from apps.sources.models import DataSource, RawFetch


def register_raw_fetch(record, *, status: str = RawFetch.Status.FETCHED) -> RawFetch:
    """Idempotent: one RawFetch per (source, sha256)."""
    meta = record.metadata
    source = DataSource.objects.get(code=record.source)
    if getattr(record, "uri", None):
        rel_path = record.uri  # object storage
    else:
        try:
            rel_path = record.data_path.resolve().relative_to(settings.REPO_ROOT.resolve()).as_posix()
        except ValueError:
            rel_path = str(record.data_path)
    pub = meta.get("publication_date")
    obj, _ = RawFetch.objects.get_or_create(
        source=source, sha256=record.sha256,
        defaults={
            "file_path": rel_path,
            "request_url": (meta.get("request") or {}).get("url", ""),
            "request_meta": meta.get("request") or {},
            "fetched_at": datetime.fromisoformat(meta["fetched_at_utc"]),
            "http_status": (meta.get("response") or {}).get("status"),
            "byte_size": meta.get("byte_size", 0),
            "publication_date": date.fromisoformat(pub) if pub else None,
            "adapter_version": meta.get("adapter_version", ""),
            "status": status,
        },
    )
    return obj
