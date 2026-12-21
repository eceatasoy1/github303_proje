"""Pandas-based event statistics (pure: rows in, dict out)."""
from collections.abc import Iterable

import numpy as np
import pandas as pd

BUCKETS = ["0-20", "20-40", "40-60", "60-80", "80-100"]
_EDGES = [0, 20, 40, 60, 80]  # left edges; 100 folds into the last bucket


def compute_stats(rows: Iterable[dict], guest_count: int, video_count: int) -> dict:
    """rows: dicts with status, quality_class, quality_score, uploaded_at."""
    df = pd.DataFrame(list(rows), columns=["status", "quality_class", "quality_score", "uploaded_at"])
    done = df[df["status"] == "done"]
    scores = pd.to_numeric(done["quality_score"], errors="coerce").dropna()

    avg = round(float(scores.mean()), 1) if len(scores) else 0.0

    dist = done["quality_class"].value_counts()
    quality_distribution = {k: int(dist.get(k, 0)) for k in ("good", "medium", "bad")}

    if len(df):
        hours = pd.to_datetime(df["uploaded_at"]).dt.hour.value_counts().sort_index()
        uploads_by_hour = [{"hour": f"{int(h):02d}:00", "count": int(c)} for h, c in hours.items()]
    else:
        uploads_by_hour = []

    idx = np.clip(np.floor(scores.to_numpy(dtype=float) / 20).astype(int), 0, len(BUCKETS) - 1)
    counts = np.bincount(idx, minlength=len(BUCKETS))
    score_histogram = [{"range": r, "count": int(c)} for r, c in zip(BUCKETS, counts)]

    return {
        "photo_count": int(len(df)),
        "video_count": int(video_count),
        "guest_count": int(guest_count),
        "avg_quality": avg,
        "quality_distribution": quality_distribution,
        "uploads_by_hour": uploads_by_hour,
        "score_histogram": score_histogram,
    }
