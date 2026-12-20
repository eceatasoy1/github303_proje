"""Multiprocessing: analyse photos in several processes at the same time.

Threads in CPython share one interpreter lock (GIL), so pure-Python work does
not get faster with more threads. Separate processes each have their own
interpreter and can use every CPU core. The cost: starting processes and
sending data between them (arguments and results are pickled).

Works with both start methods: "fork" (Linux) and "spawn" (macOS, Windows).
With "spawn", code that starts a pool must be inside
`if __name__ == "__main__":`, which __main__.py does.
"""
import multiprocessing as mp
import os
from collections.abc import Iterable
from pathlib import Path

from app.toolkit.analyzers import run_plugins


def _analyze_one(path: str) -> tuple[str, dict | None, str | None]:
    """Runs inside a worker process. Must be a top-level function so it can be pickled."""
    try:
        return path, run_plugins(path), None
    except Exception as exc:
        return path, None, str(exc) or exc.__class__.__name__


def default_processes() -> int:
    return max(1, (os.cpu_count() or 2) - 1)


def analyze_sequential(paths: Iterable[str | Path]) -> dict[str, dict]:
    """Baseline: one photo after another in this process."""
    results = {}
    for path in map(str, paths):
        _, result, error = _analyze_one(path)
        if error is None:
            results[path] = result
    return results


def analyze_in_processes(paths: Iterable[str | Path], processes: int | None = None) -> dict[str, dict]:
    """Analyse photos with a multiprocessing.Pool. Failed photos are left out."""
    paths = [str(p) for p in paths]
    if not paths:
        return {}
    processes = processes or default_processes()
    results = {}
    with mp.Pool(processes=processes) as pool:
        # imap_unordered hands out work in small chunks and yields results as they finish.
        chunk = max(1, len(paths) // (processes * 4))
        for path, result, error in pool.imap_unordered(_analyze_one, paths, chunksize=chunk):
            if error is None:
                results[path] = result
    return results
