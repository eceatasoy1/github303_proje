"""Performance comparison: run the same job in different ways and measure the time.

1. Sorting 5 000 photo records: merge_sort vs quick_sort vs Python's sorted()
2. Finding photos with score >= 70: checking every photo vs binary search
3. Analysing a folder of photos: sequential vs threads vs processes

Every method must give the same answer; only the time may differ.
Results can be saved as CSV with encoding.write_csv().
"""
import random
import statistics
import time
from collections.abc import Callable
from pathlib import Path

from app.toolkit.algorithms import lower_bound, merge_sort, quick_sort
from app.toolkit.concurrency import ThreadedBatchAnalyzer
from app.toolkit.parallel import analyze_in_processes, analyze_sequential

IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}


def measure(func: Callable[[], object], repeat: int = 3) -> tuple[float, object]:
    """Run func `repeat` times. Returns (best time in seconds, last result).

    The best run is used because it is the least disturbed by other programs.
    """
    times, result = [], None
    for _ in range(repeat):
        start = time.perf_counter()
        result = func()
        times.append(time.perf_counter() - start)
    return min(times), result


def compare(task: str, methods: dict[str, Callable[[], object]], repeat: int = 3) -> list[dict]:
    """Time each method; check they all return the same result; add speed vs the slowest."""
    rows, results = [], {}
    for name, func in methods.items():
        best, results[name] = measure(func, repeat)
        rows.append({"task": task, "method": name, "best_ms": round(best * 1000, 4)})
    first = next(iter(results.values()))
    same = all(r == first for r in results.values())
    slowest = max(r["best_ms"] for r in rows)
    for r in rows:
        r["speedup"] = round(slowest / max(r["best_ms"], 0.0001), 1)
        r["same_result"] = same
    return rows


def fake_photos(n: int, seed: int = 303) -> list[dict]:
    rng = random.Random(seed)
    return [{"id": i, "quality_score": round(rng.uniform(0, 100), 1)} for i in range(n)]


def benchmark_sorting(n: int = 5000, repeat: int = 3) -> list[dict]:
    photos = fake_photos(n)

    def key(p):
        return (p["quality_score"], p["id"])  # unique keys -> every method gives the same order

    return compare(
        f"sort {n} photos by score",
        {
            "merge_sort (own)": lambda: [p["id"] for p in merge_sort(photos, key=key)],
            "quick_sort (own)": lambda: [p["id"] for p in quick_sort(photos, key=key)],
            "sorted() (built-in, C)": lambda: [p["id"] for p in sorted(photos, key=key)],
        },
        repeat,
    )


def benchmark_search(n: int = 100_000, threshold: float = 70, repeat: int = 5) -> list[dict]:
    scores = sorted(p["quality_score"] for p in fake_photos(n))
    return compare(
        f"count scores >= {threshold} in {n}",
        {
            "linear scan O(n)": lambda: sum(1 for s in scores if s >= threshold),
            "binary search O(log n)": lambda: len(scores) - lower_bound(scores, threshold),
        },
        repeat,
    )


def image_paths(folder: str | Path) -> list[Path]:
    return sorted(p for p in Path(folder).iterdir() if p.suffix.lower() in IMAGE_SUFFIXES)


def benchmark_analysis(paths: list[Path], workers: int = 4, repeat: int = 1) -> list[dict]:
    paths = [str(p) for p in paths]

    def normalise(results: dict) -> list:
        return sorted((k, sorted(v.items())) for k, v in results.items())

    return compare(
        f"analyse {len(paths)} photos",
        {
            "sequential": lambda: normalise(analyze_sequential(paths)),
            f"threads ({workers})": lambda: normalise(ThreadedBatchAnalyzer(workers).run(paths)),
            f"processes ({workers})": lambda: normalise(analyze_in_processes(paths, workers)),
        },
        repeat,
    )


def format_table(rows: list[dict]) -> str:
    """Plain-text table for the terminal."""
    if not rows:
        return "(no results)"
    cols = list(rows[0])
    width = {c: max(len(c), *(len(str(r[c])) for r in rows)) for c in cols}
    line = "  ".join(c.ljust(width[c]) for c in cols)
    out = [line, "  ".join("-" * width[c] for c in cols)]
    out += ["  ".join(str(r[c]).ljust(width[c]) for c in cols) for r in rows]
    return "\n".join(out)


def summary(rows: list[dict]) -> str:
    """One line per task: which method was fastest."""
    by_task: dict[str, list[dict]] = {}
    for r in rows:
        by_task.setdefault(r["task"], []).append(r)
    lines = []
    for task, rs in by_task.items():
        best = min(rs, key=lambda r: r["best_ms"])
        median = statistics.median(r["best_ms"] for r in rs)
        lines.append(f"{task}: fastest = {best['method']} ({best['best_ms']} ms, median {median} ms)")
    return "\n".join(lines)
