import threading
import time

import pytest

from app.toolkit.decorators import (
    TIMINGS, logged, memoize, rate_limited, reset_timings, timed, timing_summary,
)


def test_timed_records_each_call_and_keeps_metadata():
    reset_timings()

    @timed("square")
    def square(x):
        """Square a number."""
        return x * x

    assert [square(i) for i in range(3)] == [0, 1, 4]
    assert square.__name__ == "square" and square.__doc__ == "Square a number."
    assert len(TIMINGS["square"]) == 3
    row = next(r for r in timing_summary() if r["label"] == "square")
    assert row["calls"] == 3 and row["mean_ms"] >= 0


def test_timed_records_even_when_the_function_raises():
    reset_timings()

    @timed("boom")
    def boom():
        raise ValueError("x")

    with pytest.raises(ValueError):
        boom()
    assert len(TIMINGS["boom"]) == 1


def test_logged_reraises(caplog):
    @logged
    def fail():
        raise RuntimeError("bad")

    with pytest.raises(RuntimeError):
        fail()
    assert "fail failed" in caplog.text


def test_memoize_caches_and_evicts_oldest():
    calls = []

    @memoize(maxsize=2)
    def double(x):
        calls.append(x)
        return x * 2

    assert double(1) == 2 and double(1) == 2
    assert calls == [1]
    double(2)
    double(3)  # cache full: 1 is the oldest and is dropped
    double(1)
    assert calls == [1, 2, 3, 1]
    info = double.cache_info()
    assert info["hits"] == 1 and info["size"] == 2
    double.cache_clear()
    assert double.cache_info()["size"] == 0


def test_memoize_is_thread_safe():
    @memoize(maxsize=1000)
    def ident(x):
        return x

    def work():
        for i in range(500):
            assert ident(i % 50) == i % 50

    threads = [threading.Thread(target=work) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    info = ident.cache_info()
    assert info["size"] == 50 and info["hits"] + info["misses"] == 4000


def test_rate_limited_spaces_calls():
    @rate_limited(0.05)
    def ping():
        return time.monotonic()

    stamps = [ping() for _ in range(3)]
    gaps = [b - a for a, b in zip(stamps, stamps[1:])]
    assert all(g >= 0.045 for g in gaps)
