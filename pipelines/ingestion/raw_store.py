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
    data_path: Path
    meta_path: Path
    is_new: bool
    metadata: dict[str, Any]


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
