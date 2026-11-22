"""Synthetic demo trips so the app can be tried without a data file."""
import numpy as np
import pandas as pd

KEYFRAMES = {
    "standard": [(0, 0), (60, 0), (400, 85), (900, 98), (1000, 108), (1100, 108), (1180, 99),
                 (1500, 90), (1530, 50), (1600, 0), (1820, 0), (1850, 45), (2300, 95),
                 (2500, 100), (2700, 70), (2900, 0)],
    "smooth": [(0, 0), (60, 0), (500, 80), (1500, 92), (1800, 85), (2400, 90), (2700, 0)],
    "risky": [(0, 0), (40, 0), (200, 70), (260, 112), (600, 118), (640, 60), (700, 0),
              (1000, 0), (1030, 55), (1400, 106), (1450, 40), (1500, 0)],
}
NAMES = {"standard": "Sample trip", "smooth": "Demo: smooth run", "risky": "Demo: risky run"}


def sample_name(variant: str) -> str:
    return NAMES[variant]


def sample_csv(variant: str = "standard") -> str:
    """Return a CSV string (time, speed, latitude, longitude) for a demo trip."""
    if variant not in KEYFRAMES:
        raise KeyError(variant)
    ts, vs = zip(*KEYFRAMES[variant])
    t = np.arange(0, ts[-1] + 1, 5, dtype=float)
    v = np.interp(t, ts, vs)
    v = np.where(v > 2, v + np.sin(t / 37) * 1.2, v).clip(min=0)
    cum = np.concatenate([[0], np.cumsum(v[1:] * 5 / 3600)])
    f = cum / (cum[-1] or 1)
    lat = 12.30 + 0.55 * f + 0.05 * np.sin(f * 8)   # synthetic route, not a real line
    lon = 76.64 + 0.45 * f + 0.04 * np.sin(f * 5 + 1)
    frame = pd.DataFrame({"time": t, "speed": v.round(2), "latitude": lat.round(6), "longitude": lon.round(6)})
    return frame.to_csv(index=False)