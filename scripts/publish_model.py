"""After the Colab run: bring the trained model to this PC and put its forecasts into the app — one command.

    uv run --group api --group ml --group dl python scripts/publish_model.py              # newest Colab run that promoted a model
    uv run --group api --group ml --group dl python scripts/publish_model.py <snapshot>   # a specific snapshot id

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
    names = ["models"] + [n for n in colab.list_results(snap)
                          if (n.startswith("executed-") and not n.endswith("-quick")) or n == "notebook_runs"]
    for name in names:
        files = colab.download_results(snap, name)
        print(f"downloaded {name}: {len(files)} files")
    subprocess.run([*MANAGE, "sync_model_registry"], check=True, cwd=ROOT)

    # load the production model once here: a pretrained (foundation) model downloads its weights on first load,
    # which can take minutes - after this the ML service starts from the local cache
    from pipelines.forecasting.inference import load_forecaster
    from zariya_common.config.settings import get_settings

    t0 = time.time()
    fc = load_forecaster(Path(os.environ.get("ZARIYA_MODEL_DIR") or get_settings().artifacts_dir / "models"))
    print(f"production model ready: {fc and fc.metadata['name']} ({time.time() - t0:.0f} s)")
    del fc

    env = {**os.environ, "PYTHONUNBUFFERED": "1"}
    ml = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:create_app_from_env", "--factory",
                           "--app-dir", "backend/fastapi_ml", "--port", str(PORT)], cwd=ROOT, env=env)
    try:
        if not wait_healthy(timeout=300):
            print("ML service did not start; forecasts not regenerated", file=sys.stderr)
            return 1
        # the first request loads the price history and warms the model up: give it more than the default 10 s
        out = subprocess.run([*MANAGE, "regenerate_forecasts"], check=True, cwd=ROOT, capture_output=True, text=True,
                             env={**os.environ, "FASTAPI_ML_TIMEOUT_SECONDS": "300"})
        print(out.stdout.strip())
        if "status=failed" in out.stdout:
            print("forecast run FAILED - the app still shows the previous forecasts (see the run's error above)",
                  file=sys.stderr)
            return 1
    finally:
        ml.terminate()
        ml.wait(timeout=30)
    print("done: the app now serves the new model's forecasts")
    return 0


if __name__ == "__main__":
    sys.exit(main())
