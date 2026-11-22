"""Analysis engine for LocoAnalytics.

Takes recorded locomotive trip data (time, speed and optional GPS) and returns
events, metrics, a trip score and recommendations. It only reads recorded data;
it never controls a locomotive.
"""
from __future__ import annotations

import io
import math

import numpy as np
import pandas as pd

DEFAULT_CONFIG = {
    "speed_limit": 100.0,   # km/h
    "harsh_accel": 1.0,     # km/h per second
    "harsh_brake": 1.0,     # km/h per second
    "idle_seconds": 120.0,  # stationary time that counts as prolonged idle
}
LIMITS = {
    "speed_limit": (10, 300),
    "harsh_accel": (0.1, 20),
    "harsh_brake": (0.1, 20),
    "idle_seconds": (10, 7200),
}
IDLE_SPEED = 1.0        # km/h below which the loco counts as stationary
MERGE_GAP_S = 10        # nearby harsh readings are merged into one event
MAX_SERIES_POINTS = 1500


class DataError(ValueError):
    """Raised when a file or setting cannot be used."""


def clean_config(raw: dict | None = None) -> dict:
    cfg = dict(DEFAULT_CONFIG)
    for key, (lo, hi) in LIMITS.items():
        value = (raw or {}).get(key)
        if value in (None, ""):
            continue
        try:
            number = float(value)
        except (TypeError, ValueError):
            raise DataError(f"Setting '{key}' must be a number.")
        if not lo <= number <= hi:
            raise DataError(f"Setting '{key}' must be between {lo} and {hi}.")
        cfg[key] = number
    return cfg


def fmt_time(seconds: float) -> str:
    s = int(round(seconds))
    return f"{s // 60}:{s % 60:02d}"


def load_dataframe(text: str) -> pd.DataFrame:
    """Parse CSV text into a clean frame with columns t (s), v (km/h), lat, lon."""
    try:
        raw = pd.read_csv(io.StringIO(text))
    except Exception as exc:  # pandas raises several error types
        raise DataError("The file could not be read as CSV.") from exc

    raw.columns = [str(c).strip().lower() for c in raw.columns]
    speed_col = next((c for c in raw.columns if "speed" in c), None)
    if speed_col is None:
        raise DataError('No speed column found. Name a column "speed".')
    time_col = next((c for c in raw.columns if any(k in c for k in ("time", "date", "sec"))), None)
    lat_col = next((c for c in raw.columns if c.startswith("lat")), None)
    lon_col = next((c for c in raw.columns if c.startswith(("lon", "lng"))), None)

    df = pd.DataFrame({"v": pd.to_numeric(raw[speed_col], errors="coerce")})
    if time_col is None:
        df["t"] = np.arange(len(raw), dtype=float)
    else:
        numeric = pd.to_numeric(raw[time_col], errors="coerce")
        if numeric.notna().all():
            df["t"] = numeric.astype(float)
        else:
            parsed = pd.to_datetime(raw[time_col], errors="coerce")
            df["t"] = (parsed - parsed.min()).dt.total_seconds()
    if lat_col and lon_col:
        df["lat"] = pd.to_numeric(raw[lat_col], errors="coerce")
        df["lon"] = pd.to_numeric(raw[lon_col], errors="coerce")

    df = df.dropna(subset=["t", "v"]).sort_values("t").drop_duplicates("t")
    df["v"] = df["v"].clip(lower=0)
    df = df.reset_index(drop=True)
    if len(df) < 3:
        raise DataError("Fewer than three valid rows were found. Check the speed and time values.")
    df["t"] = df["t"] - df["t"].iloc[0]
    return df


def _runs(mask: np.ndarray):
    idx = np.flatnonzero(mask)
    if idx.size == 0:
        return []
    groups = np.split(idx, np.flatnonzero(np.diff(idx) > 1) + 1)
    return [(int(g[0]), int(g[-1])) for g in groups]


def detect_events(t: np.ndarray, v: np.ndarray, cfg: dict) -> list[dict]:
    events: list[dict] = []
    limit = cfg["speed_limit"]

    for a, b in _runs(v > limit):
        peak = float(v[a:b + 1].max())
        events.append({
            "type": "Overspeed", "t": float(t[a]), "end": float(t[b]), "mag": peak,
            "detail": f"Peak {peak:.0f} km/h against a {limit:g} km/h limit, {fmt_time(t[b] - t[a])} long",
        })

    for a, b in _runs(v < IDLE_SPEED):
        if t[a] > 0 and t[b] - t[a] >= cfg["idle_seconds"]:
            events.append({
                "type": "Prolonged idle", "t": float(t[a]), "end": float(t[b]),
                "mag": float(t[b] - t[a]), "detail": f"Stationary for {fmt_time(t[b] - t[a])}",
            })

    dt = np.diff(t)
    accel = np.divide(np.diff(v), dt, out=np.zeros_like(dt), where=dt > 0)
    last: dict[str, dict] = {}
    for i in np.flatnonzero((accel > cfg["harsh_accel"]) | (accel < -cfg["harsh_brake"])):
        kind = "Harsh acceleration" if accel[i] > 0 else "Harsh braking"
        start, end, mag = float(t[i]), float(t[i + 1]), float(abs(accel[i]))
        prev = last.get(kind)
        if prev and end - prev["end"] <= MERGE_GAP_S:
            prev["end"], prev["mag"] = end, max(prev["mag"], mag)
        else:
            prev = {"type": kind, "t": start, "end": end, "mag": mag}
            events.append(prev)
            last[kind] = prev
    for e in events:
        if e["type"] in ("Harsh acceleration", "Harsh braking"):
            e["detail"] = f"Up to {e['mag']:.1f} km/h per second"

    events.sort(key=lambda e: e["t"])
    for e in events:
        e["t"], e["end"], e["mag"] = round(e["t"], 1), round(e["end"], 1), round(e["mag"], 2)
    return events


def score_trip(events: list[dict], cfg: dict) -> int:
    penalty = 0.0
    for e in events:
        if e["type"] == "Overspeed":
            penalty += 5 + 0.5 * (e["mag"] - cfg["speed_limit"])
        elif e["type"] == "Harsh braking":
            penalty += 4
        else:
            penalty += 3
    return max(0, int(math.floor(100 - penalty + 0.5)))


def verdict(score: int) -> str:
    if score >= 85:
        return "Smooth and compliant"
    return "Needs attention" if score >= 65 else "Review required"


def recommendations(events: list[dict]) -> list[str]:
    def count(kind):
        return sum(1 for e in events if e["type"] == kind)

    out = []
    if count("Overspeed"):
        out.append(f"Overspeed was found {count('Overspeed')} time(s). Review speed restrictions on those sections with the Loco Pilot and brief on early speed reduction.")
    if count("Harsh braking"):
        out.append(f"{count('Harsh braking')} harsh braking event(s). Begin braking earlier and apply it progressively to protect the train and keep the journey smooth.")
    if count("Harsh acceleration"):
        out.append(f"{count('Harsh acceleration')} sudden acceleration event(s). Notch up gradually to reduce wheel slip and energy use.")
    if count("Prolonged idle"):
        out.append(f"{count('Prolonged idle')} long halt(s). Check whether they were signal waits or avoidable, and compare against the timetable.")
    return out or ["No issues were flagged. This trip followed the configured limits and thresholds."]


def downsample(df: pd.DataFrame) -> list[dict]:
    step = max(1, math.ceil(len(df) / MAX_SERIES_POINTS))
    part = df.iloc[::step]
    if part.index[-1] != df.index[-1]:
        part = pd.concat([part, df.iloc[[-1]]])
    has_gps = "lat" in part and part[["lat", "lon"]].notna().all(axis=1).any()
    series = []
    for row in part.itertuples(index=False):
        point = {"t": round(float(row.t), 1), "v": round(float(row.v), 2)}
        if has_gps and not (pd.isna(row.lat) or pd.isna(row.lon)):
            point["lat"], point["lon"] = round(float(row.lat), 6), round(float(row.lon), 6)
        series.append(point)
    return series


def analyse(df: pd.DataFrame, config: dict | None = None) -> dict:
    cfg = clean_config(config)
    t, v = df["t"].to_numpy(), df["v"].to_numpy()
    dt = np.diff(t)
    events = detect_events(t, v, cfg)
    score = score_trip(events, cfg)
    return {
        "score": score,
        "verdict": verdict(score),
        "metrics": {
            "max": round(float(v.max()), 1),
            "avg": round(float(v.mean()), 1),
            "dist": round(float((v[1:] * dt).sum() / 3600), 2),
            "idle": round(float(dt[v[1:] < IDLE_SPEED].sum()), 1),
            "dur": round(float(t[-1]), 1),
        },
        "events": events,
        "recommendations": recommendations(events),
        "series": downsample(df),
        "config": cfg,
        "points": int(len(df)),
    }