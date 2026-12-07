from datetime import datetime

from app.services.stats import compute_stats


def row(score, status="done", cls=None, hour=20):
    if cls is None and score is not None:
        cls = "good" if score >= 70 else "medium" if score >= 40 else "bad"
    return {"status": status, "quality_class": cls, "quality_score": score,
            "uploaded_at": datetime(2026, 11, 2, hour, 15)}


def hist(stats):
    return {b["range"]: b["count"] for b in stats["score_histogram"]}


def test_bucket_edges():
    s = compute_stats([row(v) for v in (0, 20, 40, 60, 80, 100)], 0, 0)
    assert hist(s) == {"0-20": 1, "20-40": 1, "40-60": 1, "60-80": 1, "80-100": 2}
    assert list(hist(s)) == ["0-20", "20-40", "40-60", "60-80", "80-100"]


def test_empty_event():
    s = compute_stats([], guest_count=5, video_count=2)
    assert s == {
        "photo_count": 0, "video_count": 2, "guest_count": 5, "avg_quality": 0.0,
        "quality_distribution": {"good": 0, "medium": 0, "bad": 0},
        "uploads_by_hour": [],
        "score_histogram": [{"range": r, "count": 0} for r in ("0-20", "20-40", "40-60", "60-80", "80-100")],
    }


def test_only_processing_photos():
    s = compute_stats([row(None, status="processing"), row(None, status="processing", hour=9)], 0, 0)
    assert s["photo_count"] == 2
    assert s["avg_quality"] == 0
    assert s["quality_distribution"] == {"good": 0, "medium": 0, "bad": 0}
    assert sum(hist(s).values()) == 0
    assert s["uploads_by_hour"] == [{"hour": "09:00", "count": 1}, {"hour": "20:00", "count": 1}]


def test_avg_and_distribution_ignore_failed():
    s = compute_stats([row(80), row(50), row(None, status="failed")], 0, 0)
    assert s["photo_count"] == 3
    assert s["avg_quality"] == 65.0
    assert s["quality_distribution"] == {"good": 1, "medium": 1, "bad": 0}
