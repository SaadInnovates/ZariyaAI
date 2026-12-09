"""ML notebook glue: Colab snapshot transfer (fake bucket), snapshot reader, stored predictions, ranking, final fit.
SYNTHETIC data only."""

import hashlib
import io
import json
import tarfile
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from pipelines.forecasting import config as C
from pipelines.forecasting import experiment as X
from pipelines.forecasting import registry
from pipelines.forecasting.data import read_snapshot
from pipelines.forecasting.evaluate import metrics_table, pairs_table, walk_forward_predict
from pipelines.forecasting.features import build_frame
from pipelines.forecasting.inference import load_forecaster
from pipelines.forecasting.splits import walk_forward
from pipelines.tests.test_forecasting import synthetic_wide
from zariya_common.utilities import colab


class FakeS3:
    def __init__(self):
        self.store = {}

    def put_object(self, Bucket, Key, Body):
        self.store[(Bucket, Key)] = Body

    def get_object(self, Bucket, Key):
        return {"Body": io.BytesIO(self.store[(Bucket, Key)])}

    def head_object(self, Bucket, Key):
        if (Bucket, Key) not in self.store:
            raise KeyError(Key)
        return {}

    def list_objects_v2(self, Bucket, Prefix):
        return {"Contents": [{"Key": k} for b, k in sorted(self.store) if b == Bucket and k.startswith(Prefix)]}


def write_snapshot(root, snap_id="2024-12-26_abcd1234", as_of="2024-12-26"):
    wide = synthetic_wide()
    d = root / snap_id
    d.mkdir(parents=True)
    rows = []
    for sid in wide.columns:
        c, m = C.split_series_id(sid)
        rows.append(pd.DataFrame({"commodity": c, "market": m, "city": m.removesuffix("_amis"), "week_end": wide.index,
                                  "price": wide[sid].to_numpy(), "n_obs": wide[sid].notna().astype(int).to_numpy()}))
    pd.concat(rows).to_parquet(d / "weekly.parquet", index=False)
    days = pd.date_range("2018-01-01", "2024-12-25", freq="D")
    pd.DataFrame({"city": "lahore", "weather_date": days, "temp_max_c": 30.0, "temp_min_c": 20.0, "temp_mean_c": 25.0,
                  "precipitation_mm": 0.0}).to_parquet(d / "weather_daily.parquet", index=False)
    (d / "series.json").write_text(json.dumps([{"series": "tomato|lahore_amis", "passes": True, "reason": "ok"}]))
    files = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(d.iterdir())}
    (d / "manifest.json").write_text(json.dumps({"snapshot_id": snap_id, "as_of": as_of, "files_sha256": files}))
    return d


def as_archive(d):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        tar.add(d, arcname=f"data/ml_snapshots/{d.name}")
    return buf.getvalue()


@pytest.fixture
def repo(tmp_path, monkeypatch):
    monkeypatch.setattr(colab, "get_settings", lambda: SimpleNamespace(repo_root=tmp_path, data_dir=tmp_path / "data"))
    return tmp_path


# ------------------------------------------------------------------------------------------------- colab
def test_snapshot_download_and_verify(repo, tmp_path_factory):
    src = write_snapshot(tmp_path_factory.mktemp("src"))
    s3 = FakeS3()
    s3.put_object(Bucket="b", Key="exports/ml/latest.tar.gz", Body=as_archive(src))
    d = colab.fetch_snapshot("latest", client=(s3, "b"))
    assert d == repo / "data" / "ml_snapshots" / src.name
    assert colab.verify_snapshot(d)["snapshot_id"] == src.name
    assert colab.fetch_snapshot(src.name) == d                     # on disk: reused, no client needed


def test_damaged_snapshot_is_refused(repo, tmp_path_factory):
    d = write_snapshot(repo / "data" / "ml_snapshots")
    (d / "weekly.parquet").write_bytes(b"changed")
    with pytest.raises(colab.SnapshotError, match="sha256 mismatch"):
        colab.verify_snapshot(d)


def test_archive_with_foreign_paths_is_refused(repo):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        info = tarfile.TarInfo("../evil.py")
        info.size = 1
        tar.addfile(info, io.BytesIO(b"x"))
    s3 = FakeS3()
    s3.put_object(Bucket="b", Key="exports/ml/latest.tar.gz", Body=buf.getvalue())
    with pytest.raises(colab.SnapshotError, match="unexpected file"):
        colab.fetch_snapshot("latest", client=(s3, "b"))


def test_without_keys_latest_uses_local_snapshot(repo, monkeypatch):
    for n in colab.SECRET_NAMES:
        monkeypatch.delenv(n, raising=False)
    d = write_snapshot(repo / "data" / "ml_snapshots")
    assert colab.fetch_snapshot("latest") == d
    with pytest.raises(colab.SnapshotError, match="missing RAW_S3_ENDPOINT"):
        colab.fetch_snapshot("2020-01-01_00000000")


def test_results_round_trip(repo):
    out = repo / "artifacts" / "ml" / "snap" / "01"
    out.mkdir(parents=True)
    (out / "metrics.csv").write_text("a,b\n1,2\n")
    s3 = FakeS3()
    key = colab.upload_results("snap", "01_dataset_and_baselines", ["artifacts/ml/snap/01", "does/not/exist"], client=(s3, "b"))
    assert key == "exports/ml_runs/snap/01_dataset_and_baselines.tar.gz"
    (out / "metrics.csv").unlink()
    names = colab.download_results("snap", "01_dataset_and_baselines", client=(s3, "b"))
    assert names == ["artifacts/ml/snap/01/metrics.csv"] and (out / "metrics.csv").exists()


def test_resume_bookkeeping(repo):
    s3 = FakeS3()
    tag = colab.results_tag("02_arima_baseline", quick=False)
    assert colab.results_tag("02_arima_baseline", quick=True) == "02_arima_baseline-quick"
    assert not colab.results_exist("snap", tag, client=(s3, "b"))
    colab.upload_results("snap", tag, [], client=(s3, "b"))
    colab.upload_results("snap", "executed-" + tag, [], client=(s3, "b"))
    assert colab.results_exist("snap", tag, client=(s3, "b"))
    assert not colab.results_exist("snap", tag + "-quick", client=(s3, "b"))      # a quick run never counts
    assert colab.list_results("snap", client=(s3, "b")) == ["02_arima_baseline", "executed-02_arima_baseline"]


# ------------------------------------------------------------------------------------------------- experiment
def test_read_snapshot(tmp_path):
    snap = read_snapshot(write_snapshot(tmp_path))
    assert list(snap.wide.columns) == ["tomato|lahore_amis", "wheat|multan_amis"]
    assert snap.wide.index.freqstr == "W-WED" and snap.wide.iloc[10:13, 0].isna().all()
    assert ("lahore", "temp_mean_c") in snap.wweather.columns and snap.gate.passes.all()
    cut = read_snapshot(write_snapshot(tmp_path / "b", as_of="2024-12-23"))       # Monday: week of 25 Dec still running
    assert cut.wide.index[-1] == pd.Timestamp("2024-12-18")


def test_stored_predictions_align_back_to_frame(tmp_path):
    frame = build_frame(synthetic_wide(), horizons=(1, 4))
    pred = pd.Series(np.arange(len(frame), dtype=float), index=frame.index).where(frame.horizon == 1)
    X.store_predictions(frame, {"m": pred}, tmp_path / "p.parquet")
    stored = pd.read_parquet(tmp_path / "p.parquet")
    assert len(stored) == int((frame.horizon == 1).sum())
    back = X.align(frame, stored)["m"]
    pd.testing.assert_series_equal(back, pred, check_names=False)


def test_ablation_uses_earlier_training_rows():
    pytest.importorskip("xgboost")
    from pipelines.forecasting.models.xgb import XGBDirect

    seen = []

    class Spy(XGBDirect):
        def fit(self, X_, y):
            seen.append(len(X_))
            return super().fit(X_, y)

    wide = synthetic_wide()
    frame = build_frame(wide, horizons=(1,))
    folds = walk_forward(wide.index, first_origin="2024-06-05")[:1]
    feats = ["lag_1", "mom_4"]
    walk_forward_predict(frame, folds, lambda h: Spy(h, n_estimators=5), feats, horizons=(1,))
    walk_forward_predict(frame, folds, lambda h: Spy(h, n_estimators=5), feats, horizons=(1,), train_from="2018-01-03")
    assert seen[1] > seen[0]


def test_ranking_puts_gate_passers_first():
    metrics = pd.DataFrame([
        {"group": "all", "horizon": h, "model": m, "n": 10, "mae": mae, "rmse": 1, "smape": 1, "mase": mase}
        for h in C.SERVED_HORIZONS for m, mae, mase in (("xgb", 1.0, 0.9), ("arima", 0.5, 0.5), ("gru", 2.0, 1.2))
    ])
    metrics.loc[(metrics.model == "arima") & (metrics.horizon == 4), "mase"] = 1.05
    r = X.rank_candidates(metrics, ["xgb", "arima", "gru"])
    assert r.model.tolist() == ["xgb", "arima", "gru"]
    assert r.passes_gate.tolist() == [True, False, False] and "h=4" in r.reasons[1]
    assert X.gate_metrics(metrics, "xgb")["4"] == {"mase": 0.9, "mae": 1.0, "rmse": 1.0, "smape": 1.0, "n": 10}


def test_final_fit_is_servable(tmp_path):
    pytest.importorskip("xgboost")
    wide = synthetic_wide()
    frame = build_frame(wide, horizons=C.SERVED_HORIZONS)
    folds = walk_forward(wide.index, first_origin="2024-06-05")
    pairs = pairs_table(frame, folds, {"naive": frame.anchor, "xgb": frame.anchor * 0.99})
    gm = X.gate_metrics(metrics_table(pairs, ["xgb"]), "xgb")
    d = registry.model_dir(tmp_path, "xgb", "snap1")
    extra = X.fit_final("xgb", wide, None, d)
    registry.save_metadata(tmp_path, {"name": "xgb", "version": "snap1", "family": "xgboost", "horizons": [1, 2, 4],
                                      "data_snapshot_sha256": "0" * 64, "trained_until": str(wide.index[-1].date()),
                                      "metrics_by_horizon": gm, "code_commit": "test", **extra})
    registry.promote(tmp_path, "xgb", "snap1", by="test", force_reason="synthetic metrics")
    out = load_forecaster(tmp_path).forecast(wide, "tomato|lahore_amis", [1, 2, 4])
    assert set(out) == {1, 2, 4} and all(v > 0 for v in out.values())
    assert X.family_of("xgb_weather") == "xgboost" and X.family_of("lstm") == "lstm"
