"""After the Colab run: bring the trained model to this PC and put its forecasts into the app — one command.

    uv run python scripts/publish_model.py              # newest Colab run that promoted a model
    uv run python scripts/publish_model.py <snapshot>   # a specific snapshot id

Steps: download `exports/ml_runs/<snapshot>/models.tar.gz` (+ the executed notebooks) from the PRIVATE bucket into
the repo -> `manage.py sync_model_registry` -> start the ML service on 127.0.0.1:8001 for a moment ->
`manage.py regenerate_forecasts` -> stop the ML service. Needs RAW_S3_* and POSTGRES_* in `.env`.
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "packages")]

from zariya_common.utilities import colab  # noqa: E402

MANAGE = [sys.executable, str(ROOT / "backend/django_core/manage.py")]
PORT = 8001


def newest_with_models() -> str:
    s3, bucket = colab.s3_client()
    objs = s3.list_objects_v2(Bucket=bucket, Prefix=colab.RESULTS_PREFIX + "/").get("Contents", [])
    models = [o for o in objs if o["Key"].endswith("/models.tar.gz")]
    if not models:
        sys.exit("No promoted model in the bucket yet (notebook 05 uploads models.tar.gz only when a model passes the gate).")
    return max(models, key=lambda o: o["LastModified"])["Key"].split("/")[-2]


def wait_healthy(timeout: float = 90) -> bool:
    end = time.time() + timeout
    while time.time() < end:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/health", timeout=3) as r:
                if r.status == 200:
                    return True
        except OSError:
            time.sleep(2)
    return False


def main() -> int:
    colab.load_secrets()
    snap = sys.argv[1] if len(sys.argv) > 1 else newest_with_models()
    print("snapshot:", snap)
    for name in ("models", "notebook_runs"):
        try:
            files = colab.download_results(snap, name)
            print(f"downloaded {name}: {len(files)} files")
        except Exception as e:                       # notebook_runs is optional
            if name == "models":
                raise
            print(f"{name}: not available ({type(e).__name__})")
    subprocess.run([*MANAGE, "sync_model_registry"], check=True, cwd=ROOT)

    env = {**os.environ, "PYTHONUNBUFFERED": "1"}
    ml = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:create_app_from_env", "--factory",
                           "--app-dir", "backend/fastapi_ml", "--port", str(PORT)], cwd=ROOT, env=env)
    try:
        if not wait_healthy():
            print("ML service did not start; forecasts not regenerated", file=sys.stderr)
            return 1
        subprocess.run([*MANAGE, "regenerate_forecasts"], check=True, cwd=ROOT)
    finally:
        ml.terminate()
        ml.wait(timeout=30)
    print("done: the app now serves the new model's forecasts")
    return 0


if __name__ == "__main__":
    sys.exit(main())
