"""Immutable raw-data store (the "raw zone").

Every payload a source returns is saved exactly as received, with a sidecar
`.meta.json` describing where and when it came from. Files are write-once and
marked read-only; a payload whose SHA-256 is already stored for the same source
is not written again (the existing record is returned).

Layout:
    <raw_dir>/<source>/<YYYY>/<MM>/<DD>/<utc-stamp>_<sha8>.<ext>[.gz]
    <same path>.meta.json
    <raw_dir>/<source>/_index.jsonl          # sha256 -> relative path (append-only)

The hash is always computed on the *uncompressed* bytes, so compression never
changes a payload's identity.
"""

from __future__ import annotations

import gzip
import json
import os
import stat
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any, Iterator

from zariya_common.config.settings import get_settings
from zariya_common.utilities.hashing import sha256_hex
from zariya_common.utilities.timeutils import utc_now, utc_stamp

META_SCHEMA_VERSION = 1
INDEX_FILE = "_index.jsonl"


class RawStoreError(RuntimeError):
    pass


@dataclass(frozen=True)
class RawRecord:
    source: str
    sha256: str
    data_path: Path | None
    meta_path: Path | None
    is_new: bool
    metadata: dict[str, Any]
    uri: str | None = None  # set for object-storage records, e.g. s3://zariya-raw/raw/amis/ab/<sha>.gz


class RawStore:
    def __init__(self, root: Path | None = None, *, compress: bool = True, read_only_files: bool = True) -> None:
        self.root = Path(root) if root else get_settings().raw_dir
        self.compress = compress
        self.read_only_files = read_only_files
        self._index: dict[str, dict[str, str]] = {}

    # ------------------------------------------------------------------ public API
    def save(
        self,
        source: str,
        content: bytes,
        *,
        extension: str,
        request: dict[str, Any],
        response: dict[str, Any] | None = None,
        fetched_at: datetime | None = None,
        publication_date: date | None = None,
        adapter_version: str = "0",
        extra: dict[str, Any] | None = None,
    ) -> RawRecord:
        if not source or "/" in source or "\\" in source:
            raise RawStoreError(f"invalid source code: {source!r}")
        digest = sha256_hex(content)
        existing = self.find_by_hash(source, digest)
        if existing is not None:
            return existing

        fetched_at = fetched_at or utc_now()
        ext = extension.lstrip(".").lower()
        day_dir = self.root / source / f"{fetched_at:%Y}" / f"{fetched_at:%m}" / f"{fetched_at:%d}"
        day_dir.mkdir(parents=True, exist_ok=True)
        base = f"{utc_stamp(fetched_at)}_{digest[:8]}.{ext}"
        data_path = day_dir / (base + (".gz" if self.compress else ""))
        meta_path = day_dir / (base + ".meta.json")
        if data_path.exists() or meta_path.exists():
            raise RawStoreError(f"refusing to overwrite existing raw file {data_path}")

        stored = gzip.compress(content, mtime=0) if self.compress else content
        metadata = {
            "schema_version": META_SCHEMA_VERSION,
            "source": source,
            "sha256": digest,
            "byte_size": len(content),
            "stored_size": len(stored),
            "compression": "gzip" if self.compress else None,
            "extension": ext,
            "fetched_at_utc": fetched_at.isoformat(),
            "publication_date": publication_date.isoformat() if publication_date else None,
            "adapter_version": adapter_version,
            "request": request,
            "response": response or {},
            "extra": extra or {},
            "data_file": data_path.name,
        }
        self._write_once(data_path, stored)
        self._write_once(meta_path, json.dumps(metadata, indent=2, ensure_ascii=False, default=str).encode("utf-8"))
        rel = data_path.relative_to(self.root / source).as_posix()
        entry = {"sha256": digest, "data": rel, "meta": meta_path.relative_to(self.root / source).as_posix()}
        with (self.root / source / INDEX_FILE).open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry) + "\n")
        self._load_index(source)[digest] = entry
        return RawRecord(source, digest, data_path, meta_path, True, metadata)

    def find_by_hash(self, source: str, digest: str) -> RawRecord | None:
        entry = self._load_index(source).get(digest)
        if entry is None:
            return None
        base = self.root / source
        meta_path = base / entry["meta"]
        metadata = json.loads(meta_path.read_text(encoding="utf-8"))
        return RawRecord(source, digest, base / entry["data"], meta_path, False, metadata)

    def read_by_hash(self, source: str, digest: str) -> bytes:
        """Content of a stored payload by its hash (hash verified)."""
        record = self.find_by_hash(source, digest)
        if record is None:
            raise RawStoreError(f"no raw payload {source}/{digest}")
        return self.read_bytes(record)

    def read_bytes(self, record: RawRecord) -> bytes:
        raw = record.data_path.read_bytes()
        content = gzip.decompress(raw) if record.metadata.get("compression") == "gzip" else raw
        if sha256_hex(content) != record.sha256:
            raise RawStoreError(f"hash mismatch for {record.data_path} - raw file was modified")
        return content

    def iter_records(self, source: str) -> Iterator[RawRecord]:
        for digest in list(self._load_index(source)):
            rec = self.find_by_hash(source, digest)
            if rec is not None:
                yield rec

    # ------------------------------------------------------------------ internals
    def _load_index(self, source: str) -> dict[str, dict[str, str]]:
        if source not in self._index:
            idx: dict[str, dict[str, str]] = {}
            path = self.root / source / INDEX_FILE
            if path.exists():
                for line in path.read_text(encoding="utf-8").splitlines():
                    if line.strip():
                        entry = json.loads(line)
                        idx[entry["sha256"]] = entry
            self._index[source] = idx
        return self._index[source]

    def _write_once(self, path: Path, payload: bytes) -> None:
        tmp = path.with_name(path.name + ".tmp")
        with tmp.open("xb") as fh:  # "x" = fail if the file already exists
            fh.write(payload)
            fh.flush()
            os.fsync(fh.fileno())
        if path.exists():
            tmp.unlink()
            raise RawStoreError(f"refusing to overwrite existing raw file {path}")
        tmp.rename(path)
        if self.read_only_files:
            os.chmod(path, stat.S_IREAD | stat.S_IRGRP | stat.S_IROTH)


# ============================================================================ object storage
class S3RawStore:
    """Raw zone in S3-compatible object storage (Supabase Storage, R2, B2...).

    Keys are content-addressed, so a payload can never be stored twice or overwritten:
        raw/<source>/<sha[:2]>/<sha256>.gz          gzip of the exact bytes
        raw/<source>/<sha[:2]>/<sha256>.meta.json   same metadata as the local store
    """

    def __init__(self, client, bucket: str, prefix: str = "raw") -> None:
        self.client = client
        self.bucket = bucket
        self.prefix = prefix.strip("/")

    @classmethod
    def from_env(cls) -> "S3RawStore":
        import boto3
        from botocore.config import Config

        env = os.environ
        client = boto3.client(
            "s3", endpoint_url=env["RAW_S3_ENDPOINT"], region_name=env.get("RAW_S3_REGION"),
            aws_access_key_id=env["RAW_S3_ACCESS_KEY_ID"], aws_secret_access_key=env["RAW_S3_SECRET_ACCESS_KEY"],
            config=Config(s3={"addressing_style": "path"}, retries={"max_attempts": 8, "mode": "standard"}))
        return cls(client, env["RAW_S3_BUCKET"])

    def _keys(self, source: str, digest: str) -> tuple[str, str]:
        base = f"{self.prefix}/{source}/{digest[:2]}/{digest}"
        return base + ".gz", base + ".meta.json"

    def _exists(self, key: str) -> bool:
        from botocore.exceptions import ClientError

        try:
            self.client.head_object(Bucket=self.bucket, Key=key)
            return True
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") in ("404", "NoSuchKey", "NotFound"):
                return False
            raise

    def _record(self, source: str, digest: str, metadata: dict, is_new: bool) -> RawRecord:
        data_key, _ = self._keys(source, digest)
        return RawRecord(source, digest, None, None, is_new, metadata, uri=f"s3://{self.bucket}/{data_key}")

    def save(self, source: str, content: bytes, *, extension: str, request: dict[str, Any],
             response: dict[str, Any] | None = None, fetched_at: datetime | None = None,
             publication_date: date | None = None, adapter_version: str = "0",
             extra: dict[str, Any] | None = None) -> RawRecord:
        if not source or "/" in source or "\\" in source:
            raise RawStoreError(f"invalid source code: {source!r}")
        digest = sha256_hex(content)
        existing = self.find_by_hash(source, digest)
        if existing is not None:
            return existing
        fetched_at = fetched_at or utc_now()
        stored = gzip.compress(content, mtime=0)
        data_key, meta_key = self._keys(source, digest)
        metadata = {
            "schema_version": META_SCHEMA_VERSION, "source": source, "sha256": digest,
            "byte_size": len(content), "stored_size": len(stored), "compression": "gzip",
            "extension": extension.lstrip(".").lower(), "fetched_at_utc": fetched_at.isoformat(),
            "publication_date": publication_date.isoformat() if publication_date else None,
            "adapter_version": adapter_version, "request": request, "response": response or {},
            "extra": extra or {}, "data_file": data_key,
        }
        self.client.put_object(Bucket=self.bucket, Key=data_key, Body=stored, ContentType="application/gzip")
        self.client.put_object(Bucket=self.bucket, Key=meta_key, ContentType="application/json",
                               Body=json.dumps(metadata, indent=2, ensure_ascii=False, default=str).encode("utf-8"))
        return self._record(source, digest, metadata, True)

    def copy_record(self, record: RawRecord, content: bytes) -> RawRecord:
        """Copy a payload from another store keeping its ORIGINAL metadata (provenance); idempotent."""
        if sha256_hex(content) != record.sha256:
            raise RawStoreError(f"hash mismatch while copying {record.source}:{record.sha256[:8]}")
        existing = self.find_by_hash(record.source, record.sha256)
        if existing is not None:
            return existing
        data_key, meta_key = self._keys(record.source, record.sha256)
        stored = gzip.compress(content, mtime=0)
        metadata = {**record.metadata, "compression": "gzip", "stored_size": len(stored), "data_file": data_key,
                    "copied_from": record.metadata.get("data_file")}
        self.client.put_object(Bucket=self.bucket, Key=data_key, Body=stored, ContentType="application/gzip")
        self.client.put_object(Bucket=self.bucket, Key=meta_key, ContentType="application/json",
                               Body=json.dumps(metadata, indent=2, ensure_ascii=False, default=str).encode("utf-8"))
        return self._record(record.source, record.sha256, metadata, True)

    def find_by_hash(self, source: str, digest: str) -> RawRecord | None:
        _, meta_key = self._keys(source, digest)
        if not self._exists(meta_key):
            return None
        metadata = json.loads(self.client.get_object(Bucket=self.bucket, Key=meta_key)["Body"].read())
        return self._record(source, digest, metadata, False)

    def read_by_hash(self, source: str, digest: str) -> bytes:
        """Content of a stored payload by its hash (one GET; hash verified)."""
        return self.read_bytes(RawRecord(source, digest, None, None, False, {}))

    def read_bytes(self, record: RawRecord) -> bytes:
        data_key, _ = self._keys(record.source, record.sha256)
        content = gzip.decompress(self.client.get_object(Bucket=self.bucket, Key=data_key)["Body"].read())
        if sha256_hex(content) != record.sha256:
            raise RawStoreError(f"hash mismatch for s3://{self.bucket}/{data_key}")
        return content


def get_raw_store():
    """The configured raw zone: RAW_STORE_BACKEND=local (default, data/raw) or s3 (object storage)."""
    backend = os.environ.get("RAW_STORE_BACKEND", "local").lower()
    if backend == "s3":
        return S3RawStore.from_env()
    if backend == "local":
        return RawStore()
    raise RawStoreError(f"unknown RAW_STORE_BACKEND={backend!r}")
