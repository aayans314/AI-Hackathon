"""Features for flood-onset prediction. Uses only data up to day t (no leakage),
except optional future rain, which stands in for a rain forecast."""
import numpy as np
import pandas as pd

BASE_FEATURES = ["q_rel", "dq1", "dq2", "dq3", "dq7", "q_max7_rel",
                 "rain_0", "rain_3d", "rain_7d", "rain_14d", "rain_30d",
                 "doy_sin", "doy_cos"]


def feature_list(horizon, with_future_rain):
    extra = [f"rain_next{k}" for k in range(1, horizon + 1)] if with_future_rain else []
    return BASE_FEATURES + extra


def build_features(df, horizon, threshold, with_future_rain=False):
    """df: columns date, discharge, rain_mm (daily). Returns one row per day."""
    df = df.copy()
    df["date"] = pd.to_datetime(df["date"])
    df = df.sort_values("date").set_index("date")
    df = df[~df.index.duplicated(keep="first")].asfreq("D")  # continuous days

    q, r = df["discharge"], df["rain_mm"]
    out = pd.DataFrame(index=df.index)
    out["q"] = q
    out["q_rel"] = q / threshold
    for k in (1, 2, 3, 7):
        out[f"dq{k}"] = (q - q.shift(k)) / threshold
    out["q_max7_rel"] = q.rolling(7, min_periods=7).max() / threshold
    out["rain_0"] = r
    for w in (3, 7, 14, 30):
        out[f"rain_{w}d"] = r.rolling(w, min_periods=w).sum()
    doy = out.index.dayofyear
    out["doy_sin"] = np.sin(2 * np.pi * doy / 365.25)
    out["doy_cos"] = np.cos(2 * np.pi * doy / 365.25)
    if with_future_rain:
        for k in range(1, horizon + 1):
            out[f"rain_next{k}"] = r.shift(-k)

    future = pd.concat([q.shift(-k) for k in range(1, horizon + 1)], axis=1)
    fut_max = future.max(axis=1, skipna=False)
    out["label"] = np.where(fut_max.isna(), np.nan, (fut_max >= threshold).astype(float))
    out["below_now"] = q < threshold
    return out.reset_index()
