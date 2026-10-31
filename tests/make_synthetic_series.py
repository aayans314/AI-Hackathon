"""TEST FIXTURE ONLY. Fake monsoon rain + river series to check the pipeline runs.
Never use for the demo."""
import numpy as np, pandas as pd, os
rng = np.random.default_rng(42)
d = pd.date_range("1990-01-01", "2025-12-31", freq="D")
doy = d.dayofyear.values
monsoon = np.exp(-((doy - 205) / 40.0) ** 2)            # peaks late July
wet = rng.random(len(d)) < (0.1 + 0.75 * monsoon)
rain = np.where(wet, rng.gamma(0.8, 6 + 30 * monsoon), 0.0)
burst = rng.random(len(d)) < 0.004 * monsoon * 10       # rare extreme storms
rain = rain + np.where(burst, rng.gamma(3, 40), 0.0)
S, q = 0.0, []
for i, r in enumerate(rain):
    S = 0.85 * S + r                                     # linear reservoir
    q.append(50 + 120 * monsoon[i] + 6.0 * S)            # base + snowmelt + runoff
df = pd.DataFrame({"date": d, "discharge": q, "rain_mm": rain})
df.loc[rng.choice(len(df), 30, replace=False), "rain_mm"] = np.nan   # some gaps
df = df.drop(index=rng.choice(len(df), 5, replace=False))            # missing days
out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "_synthetic_test.csv")
df.to_csv(out, index=False); print("wrote", out, len(df))
