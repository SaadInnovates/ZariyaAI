"""Move notebook results between GitHub Actions and this PC through the PRIVATE Supabase Storage bucket.

Real AMIS data must not be published (the repo is public, and so are workflow artifacts), so cloud notebook
runs pack their outputs into one archive in the private bucket (prefix `exports/`), and you download it here.

    uv run python scripts/cloud_results.py upload <tag>      # in GitHub Actions: pack + upload
    uv run python scripts/cloud_results.py download <tag>    # on the PC: download + unpack into the repo
    uv run python scripts/cloud_results.py list              # show available archives

Packed paths: artifacts/notebook_runs, artifacts/figures, data/processed (the notebook-04 panel).
Needs RAW_S3_* settings (.env locally, secrets in Actions).
"""

from __future__ import annotations

import io
import os
import sys
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PATHS = ["artifacts/notebook_runs", "artifacts/figures", "data/processed"]
PREFIX = "exports/notebooks"


def client():
    try:
        from dotenv import load_dotenv
        load_dotenv(ROOT / ".env")
    except ImportError:
        pass
    import boto3
    return boto3.client("s3", endpoint_url=os.environ["RAW_S3_ENDPOINT"], region_name=os.environ.get("RAW_S3_REGION"),
                        aws_access_key_id=os.environ["RAW_S3_ACCESS_KEY_ID"],
                        aws_secret_access_key=os.environ["RAW_S3_SECRET_ACCESS_KEY"]), os.environ.get("RAW_S3_BUCKET", "zariya-raw")


def upload(tag: str) -> None:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for p in PATHS:
            if (ROOT / p).exists():
                tar.add(ROOT / p, arcname=p)
    s3, bucket = client()
    key = f"{PREFIX}/{tag}.tar.gz"
    s3.put_object(Bucket=bucket, Key=key, Body=buf.getvalue())
    print(f"uploaded {len(buf.getvalue()) / 1e6:.1f} MB to {bucket}/{key}")


def download(tag: str) -> None:
    s3, bucket = client()
    key = f"{PREFIX}/{tag}.tar.gz"
    data = s3.get_object(Bucket=bucket, Key=key)["Body"].read()
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
        tar.extractall(ROOT, filter="data")          # 'data' filter: no absolute paths / links outside ROOT
        names = tar.getnames()
    runs = sorted({"/".join(n.split("/")[:4]) for n in names if n.startswith("artifacts/notebook_runs/") and n.count("/") >= 3})
    print(f"downloaded {len(data) / 1e6:.1f} MB from {bucket}/{key}; run folders:", *runs, sep="\n  ")


def list_() -> None:
    s3, bucket = client()
    for o in s3.list_objects_v2(Bucket=bucket, Prefix=PREFIX + "/").get("Contents", []):
        print(o["LastModified"], f"{o['Size'] / 1e6:.1f} MB", o["Key"])


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "upload" and len(sys.argv) == 3:
        upload(sys.argv[2])
    elif cmd == "download" and len(sys.argv) == 3:
        download(sys.argv[2])
    elif cmd == "list":
        list_()
    else:
        sys.exit(__doc__)
