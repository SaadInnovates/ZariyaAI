"""Small global GRU / LSTM (PyTorch) — the executed deep-learning model required by Sprint 4 (ML-xx P0).

Input per (series, origin): the last WINDOW weeks as two channels — log(value / anchor) and an `observed` mask
(value = last observed value carried forward INSIDE the model input only; stored data is never filled) — plus
one-hot commodity and city. Output: log(y[t+h] / anchor) for every horizon at once; the loss ignores horizons whose
target is missing or not yet known at the fold start (masked MSE). Early stopping uses the most recent 15 % of the
training origins (time-ordered, never shuffled across the split).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from pipelines.forecasting import config as C
from pipelines.forecasting.data import anchor as anchor_of
from pipelines.forecasting.splits import Fold

WINDOW = 52


@dataclass
class Sequences:
    keys: pd.DataFrame          # series, origin, anchor
    x: np.ndarray               # (n, WINDOW, 2)
    static: np.ndarray          # (n, n_commodities + n_cities)
    y: np.ndarray               # (n, n_horizons) log ratio, NaN = unknown
    target_week: np.ndarray     # (n, n_horizons) datetime64


def build_sequences(wide: pd.DataFrame, horizons=C.EVALUATED_HORIZONS, window: int = WINDOW) -> Sequences:
    value, age = anchor_of(wide)
    keys, xs, statics, ys, tws = [], [], [], [], []
    for sid in wide.columns:
        commodity, market = C.split_series_id(sid)
        city = market.removesuffix(C.MARKET_SUFFIX)
        st = np.zeros(len(C.CORE_COMMODITIES) + len(C.CITIES), dtype="float32")
        if commodity in C.CORE_COMMODITIES:
            st[C.CORE_COMMODITIES.index(commodity)] = 1
        if city in C.CITIES:
            st[len(C.CORE_COMMODITIES) + C.CITIES.index(city)] = 1
        v = value[sid].to_numpy()
        obs = wide[sid].notna().to_numpy()
        a_age = age[sid].to_numpy()
        raw = wide[sid].to_numpy()
        for i in range(window - 1, len(wide)):
            a = v[i]
            if np.isnan(a) or a_age[i] > C.MAX_ANCHOR_AGE_WEEKS:
                continue
            win = v[i - window + 1:i + 1]
            x = np.stack([np.nan_to_num(np.log(win / a), nan=0.0), obs[i - window + 1:i + 1].astype(float)], axis=1)
            y = np.array([np.log(raw[i + h] / a) if i + h < len(raw) else np.nan for h in horizons])
            keys.append((sid, wide.index[i], a))
            xs.append(x)
            statics.append(st)
            ys.append(y)
            tws.append([wide.index[i] + pd.Timedelta(weeks=h) for h in horizons])
    return Sequences(pd.DataFrame(keys, columns=["series", "origin", "anchor"]), np.asarray(xs, "float32"),
                     np.asarray(statics, "float32"), np.asarray(ys, "float32"), np.asarray(tws, "datetime64[ns]"))


def _net(kind: str, hidden: int, n_static: int, n_out: int):
    import torch.nn as nn

    class Net(nn.Module):
        def __init__(self):
            super().__init__()
            rnn = nn.GRU if kind == "gru" else nn.LSTM
            self.rnn = rnn(input_size=2, hidden_size=hidden, num_layers=1, batch_first=True)
            self.head = nn.Sequential(nn.Linear(hidden + n_static, hidden), nn.ReLU(), nn.Linear(hidden, n_out))

        def forward(self, x, s):
            out, _ = self.rnn(x)
            return self.head(__import__("torch").cat([out[:, -1, :], s], dim=1))

    return Net()


def _train(seq: Sequences, y_train: np.ndarray, idx: np.ndarray, kind: str, hidden: int, epochs: int, lr: float,
           batch: int, patience: int, device: str):
    """Train one network on rows `idx` (time-ordered split: last 15 % = early-stopping validation)."""
    import torch

    origins = seq.keys.origin.to_numpy()
    idx = idx[np.argsort(origins[idx], kind="stable")]
    cut = int(len(idx) * 0.85)
    tr, va = idx[:cut], idx[cut:]
    model = _net(kind, hidden, seq.static.shape[1], y_train.shape[1]).to(device)
    opt = torch.optim.Adam(model.parameters(), lr=lr)
    X, S = torch.tensor(seq.x, device=device), torch.tensor(seq.static, device=device)
    Y = torch.tensor(np.nan_to_num(y_train), device=device)
    M = torch.tensor(~np.isnan(y_train), dtype=torch.float32, device=device)

    def loss_on(ids):
        p = model(X[ids], S[ids])
        return ((p - Y[ids]) ** 2 * M[ids]).sum() / M[ids].sum().clamp(min=1)

    best, best_state, bad, epoch = float("inf"), None, 0, 0
    for epoch in range(epochs):
        model.train()
        perm = tr[np.random.permutation(len(tr))]
        for b in range(0, len(perm), batch):
            opt.zero_grad()
            loss = loss_on(torch.tensor(perm[b:b + batch], device=device))
            loss.backward()
            opt.step()
        model.eval()
        with torch.no_grad():
            v = float(loss_on(torch.tensor(va, device=device)))
        if v < best - 1e-6:
            best, best_state, bad = v, {k: t.clone() for k, t in model.state_dict().items()}, 0
        else:
            bad += 1
            if bad >= patience:
                break
    model.load_state_dict(best_state)
    model.eval()
    return model, {"train": len(tr), "val": len(va), "epochs": epoch + 1, "val_loss": best}


def _trainable(seq: Sequences, until: pd.Timestamp, train_from: str) -> tuple[np.ndarray, np.ndarray]:
    """Targets known at `until` (others masked) and the rows that have at least one such target."""
    origins = seq.keys.origin.to_numpy()
    y_train = np.where(seq.target_week <= np.datetime64(pd.Timestamp(until)), seq.y, np.nan)
    use = (origins >= np.datetime64(pd.Timestamp(train_from))) & ~np.all(np.isnan(y_train), axis=1)
    return y_train, np.flatnonzero(use)


def predict_last(model, seq: Sequences, rows: np.ndarray, device: str = "cpu") -> np.ndarray:
    """Log-ratio predictions (n, n_horizons) for the given sequence rows."""
    import torch

    with torch.no_grad():
        return model(torch.tensor(seq.x[rows], device=device), torch.tensor(seq.static[rows], device=device)).cpu().numpy()


def walk_forward_rnn(wide: pd.DataFrame, folds: list[Fold], horizons=C.EVALUATED_HORIZONS, kind: str = "gru",
                     hidden: int = 32, epochs: int = 60, lr: float = 1e-3, batch: int = 256, patience: int = 8,
                     refit_every: int = 1, train_from: str = C.TRAIN_FROM, seed: int = 42,
                     device: str | None = None) -> tuple[pd.DataFrame, list[dict]]:
    """Predictions [series, origin, horizon, <kind>] for the test origins + a per-fold training log.
    `refit_every=k` refits every k folds (the model in between is the last one fitted - still trained only on
    targets known at its own fit date)."""
    import torch

    torch.manual_seed(seed)
    np.random.seed(seed)
    device = device or ("cuda" if torch.cuda.is_available() else "cpu")
    seq = build_sequences(wide, horizons)
    origins = pd.DatetimeIndex(seq.keys.origin)
    rows, log = [], []
    model = None
    for n, fold in enumerate(folds):
        if model is None or n % refit_every == 0:
            y_train, idx = _trainable(seq, fold.start, train_from)
            if len(idx) < 200:
                continue
            model, info = _train(seq, y_train, idx, kind, hidden, epochs, lr, batch, patience, device)
            log.append({"fold": fold.number, "fit_date": str(fold.start.date()), **info})
        test = np.flatnonzero(origins.isin(pd.DatetimeIndex(fold.test_origins)))
        if len(test) == 0:
            continue
        p = predict_last(model, seq, test, device)
        for j, i in enumerate(test):
            k = seq.keys.iloc[i]
            for hi, h in enumerate(horizons):
                rows.append({"series": k.series, "origin": k.origin, "horizon": h, kind: float(k.anchor * np.exp(p[j, hi]))})
    return pd.DataFrame(rows, columns=["series", "origin", "horizon", kind]), log


def fit_final(wide: pd.DataFrame, horizons=C.SERVED_HORIZONS, kind: str = "gru", hidden: int = 32, epochs: int = 60,
              lr: float = 1e-3, batch: int = 256, patience: int = 8, train_from: str = C.TRAIN_FROM, seed: int = 42,
              device: str | None = None):
    """Production fit on every target known at the last week of `wide`. Returns (model, config)."""
    import torch

    torch.manual_seed(seed)
    np.random.seed(seed)
    device = device or ("cuda" if torch.cuda.is_available() else "cpu")
    seq = build_sequences(wide, horizons)
    y_train, idx = _trainable(seq, wide.index[-1], train_from)
    model, info = _train(seq, y_train, idx, kind, hidden, epochs, lr, batch, patience, device)
    config = {"kind": kind, "hidden": hidden, "horizons": list(horizons), "window": WINDOW, "train_info": info}
    return model.cpu(), config


def save(model, config: dict, directory) -> None:
    import json
    from pathlib import Path

    import torch

    d = Path(directory)
    d.mkdir(parents=True, exist_ok=True)
    torch.save(model.state_dict(), d / "state_dict.pt")
    (d / "rnn_config.json").write_text(json.dumps(config, indent=2), encoding="utf-8")


def load(directory):
    import json
    from pathlib import Path

    import torch

    d = Path(directory)
    config = json.loads((d / "rnn_config.json").read_text(encoding="utf-8"))
    model = _net(config["kind"], config["hidden"], len(C.CORE_COMMODITIES) + len(C.CITIES), len(config["horizons"]))
    model.load_state_dict(torch.load(d / "state_dict.pt", map_location="cpu", weights_only=True))
    model.eval()
    return model, config
