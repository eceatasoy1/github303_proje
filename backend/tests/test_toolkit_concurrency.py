import threading

import pytest

from app.toolkit.concurrency import (
    SafeTally, ThreadedBatchAnalyzer, UnsafeTally, forced_lost_update, race_demo,
)
from app.toolkit.parallel import analyze_sequential
from tests.conftest import FIXTURES

PATHS = [str(FIXTURES / n) for n in ("sharp.jpg", "blurred.jpg", "dark.jpg")]


def test_threads_give_the_same_results_as_sequential():
    assert ThreadedBatchAnalyzer(workers=3).run(PATHS) == analyze_sequential(PATHS)


def test_threads_really_run_in_parallel_workers():
    seen = set()
    lock = threading.Lock()

    def job(path):
        with lock:
            seen.add(threading.current_thread().name)
        threading.Event().wait(0.02)  # let other workers pick up items
        return {"path": path}

    batch = ThreadedBatchAnalyzer(workers=4, job=job)
    batch.run([f"p{i}" for i in range(20)])
    assert batch.processed == 20 and len(batch.results) == 20
    assert len(seen) > 1 and all(n.startswith("analyzer-") for n in seen)


def test_bad_files_are_recorded_not_fatal(tmp_path):
    bad = tmp_path / "broken.jpg"
    bad.write_bytes(b"not an image")
    batch = ThreadedBatchAnalyzer(workers=2)
    results = batch.run(PATHS + [bad])
    assert set(results) == set(PATHS)
    assert list(batch.errors) == [str(bad)]
    assert batch.processed == 4


def test_workers_must_be_positive():
    with pytest.raises(ValueError):
        ThreadedBatchAnalyzer(workers=0)


def test_forced_interleaving_loses_an_update_without_lock():
    assert forced_lost_update(UnsafeTally) == 1  # wrong: one update lost, every time


def test_lock_prevents_the_lost_update():
    assert forced_lost_update(SafeTally) == 2


def test_safe_tally_is_exact_under_load():
    report = race_demo(threads=6, per_thread=500)
    assert report["safe"]["counted"] == report["expected"] == 3000
    assert report["safe"]["lost_updates"] == 0
    assert 0 <= report["unsafe"]["lost_updates"] <= 3000  # usually > 0, depends on the scheduler


def test_tally_classifies_with_team_thresholds():
    t = SafeTally()
    for s in (39.9, 40, 69.9, 70):
        t.add_score(s)
    assert t.counts == {"good": 1, "medium": 2, "bad": 1}
