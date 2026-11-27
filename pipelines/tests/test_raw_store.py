import gzip
import json
from datetime import datetime, timezone

import pytest

from pipelines.ingestion.raw_store import RawStore, RawStoreError

TS = datetime(2026, 11, 27, 8, 15, 30, tzinfo=timezone.utc)


def save(store, content=b"<html>prices</html>", source="amis", ts=TS):
    return store.save(source, content, extension="html", request={"method": "GET", "url": "http://x"},
                      response={"status": 200}, fetched_at=ts, adapter_version="t")


def test_save_writes_compressed_payload_and_metadata(tmp_path):
    store = RawStore(tmp_path)
    rec = save(store)
    assert rec.is_new
    assert rec.data_path.name.endswith(".html.gz")
    assert rec.data_path.parent == tmp_path / "amis" / "2026" / "11" / "27"
    assert gzip.decompress(rec.data_path.read_bytes()) == b"<html>prices</html>"
    meta = json.loads(rec.meta_path.read_text(encoding="utf-8"))
    assert meta["sha256"] == rec.sha256
    assert meta["byte_size"] == len(b"<html>prices</html>")
    assert meta["fetched_at_utc"] == TS.isoformat()
    assert store.read_bytes(rec) == b"<html>prices</html>"


def test_same_payload_is_stored_once(tmp_path):
    store = RawStore(tmp_path)
    first = save(store)
    again = save(RawStore(tmp_path), ts=datetime(2026, 11, 28, tzinfo=timezone.utc))  # new instance reads index
    assert not again.is_new
    assert again.data_path == first.data_path
    assert len(list((tmp_path / "amis").rglob("*.gz"))) == 1


def test_different_payload_creates_new_file(tmp_path):
    store = RawStore(tmp_path)
    a = save(store, b"a")
    b = save(store, b"b")
    assert a.data_path != b.data_path and b.is_new


def test_files_are_read_only_and_never_overwritten(tmp_path):
    store = RawStore(tmp_path)
    rec = save(store)
    with pytest.raises(PermissionError):
        rec.data_path.open("ab")
    fresh = RawStore(tmp_path)
    fresh._index["amis"] = {}  # simulate a lost index: the file name collision must still be refused
    with pytest.raises((RawStoreError, FileExistsError)):
        save(fresh)


def test_tampering_is_detected(tmp_path):
    store = RawStore(tmp_path, read_only_files=False)
    rec = save(store)
    rec.data_path.write_bytes(gzip.compress(b"changed"))
    with pytest.raises(RawStoreError):
        store.read_bytes(rec)


def test_invalid_source_rejected(tmp_path):
    with pytest.raises(RawStoreError):
        save(RawStore(tmp_path), source="../evil")
