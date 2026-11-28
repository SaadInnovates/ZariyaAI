"""S3RawStore against an in-memory fake S3 client (no network, no real bucket)."""

import io
from datetime import datetime, timezone

import pytest
from botocore.exceptions import ClientError

from pipelines.ingestion.raw_store import RawStoreError, S3RawStore, get_raw_store, RawStore


class FakeS3:
    def __init__(self):
        self.objects = {}
        self.puts = 0

    def put_object(self, Bucket, Key, Body, ContentType=None):
        self.objects[(Bucket, Key)] = bytes(Body)
        self.puts += 1

    def get_object(self, Bucket, Key):
        return {"Body": io.BytesIO(self.objects[(Bucket, Key)])}

    def head_object(self, Bucket, Key):
        if (Bucket, Key) not in self.objects:
            raise ClientError({"Error": {"Code": "404"}}, "HeadObject")
        return {}


TS = datetime(2026, 11, 28, 6, tzinfo=timezone.utc)


def save(store, body=b"<html>p</html>"):
    return store.save("amis", body, extension="html", request={"url": "http://x"}, fetched_at=TS)


def test_content_addressed_save_and_read():
    s3 = FakeS3(); store = S3RawStore(s3, "zariya-raw")
    rec = save(store)
    assert rec.is_new and rec.uri == f"s3://zariya-raw/raw/amis/{rec.sha256[:2]}/{rec.sha256}.gz"
    assert store.read_bytes(rec) == b"<html>p</html>"
    assert rec.metadata["fetched_at_utc"] == TS.isoformat() and rec.metadata["compression"] == "gzip"


def test_same_payload_is_not_uploaded_twice():
    s3 = FakeS3(); store = S3RawStore(s3, "b")
    save(store); puts = s3.puts
    again = save(S3RawStore(s3, "b"))
    assert not again.is_new and s3.puts == puts


def test_tampering_detected():
    s3 = FakeS3(); store = S3RawStore(s3, "b")
    rec = save(store)
    import gzip
    s3.objects[("b", f"raw/amis/{rec.sha256[:2]}/{rec.sha256}.gz")] = gzip.compress(b"changed")
    with pytest.raises(RawStoreError):
        store.read_bytes(rec)


def test_factory(monkeypatch):
    monkeypatch.setenv("RAW_STORE_BACKEND", "local")
    assert isinstance(get_raw_store(), RawStore)
    monkeypatch.setenv("RAW_STORE_BACKEND", "ftp")
    with pytest.raises(RawStoreError):
        get_raw_store()


def test_copy_record_keeps_original_provenance(tmp_path):
    local = RawStore(tmp_path)
    rec = local.save("amis", b"<html>old</html>", extension="html", request={"url": "http://x", "requested_date": "2020-01-15"},
                     fetched_at=TS)
    s3 = FakeS3(); store = S3RawStore(s3, "b")
    new = store.copy_record(rec, local.read_bytes(rec))
    assert new.metadata["fetched_at_utc"] == TS.isoformat()
    assert new.metadata["request"]["requested_date"] == "2020-01-15"
    assert store.read_bytes(new) == b"<html>old</html>"
    assert store.copy_record(rec, local.read_bytes(rec)).is_new is False  # idempotent
