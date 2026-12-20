"""Reusable decorators: timing, logging, caching and rate limiting.

All of them keep the wrapped function's name and docstring (functools.wraps)
and are safe to use from several threads at once (each shared state has a Lock).
"""
import functools
import logging
import threading
import time
from collections import OrderedDict, defaultdict

log = logging.getLogger("app.toolkit")

# label -> list of durations in seconds. Shared by every @timed function.
TIMINGS: dict[str, list[float]] = defaultdict(list)
_timings_lock = threading.Lock()


def timed(label: str | None = None):
    """Measure how long each call takes and store it in TIMINGS[label].

    Usage:  @timed()  or  @timed("analysis")
    """

    def decorate(func):
        key = label or func.__qualname__

        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            start = time.perf_counter()
            try:
                return func(*args, **kwargs)
            finally:
                elapsed = time.perf_counter() - start
                with _timings_lock:
                    TIMINGS[key].append(elapsed)

        return wrapper

    return decorate


def timing_summary() -> list[dict]:
    """One row per label: number of calls, total and mean time in milliseconds."""
    with _timings_lock:
        items = {k: list(v) for k, v in TIMINGS.items()}
    return [
        {
            "label": k,
            "calls": len(v),
            "total_ms": round(sum(v) * 1000, 3),
            "mean_ms": round(sum(v) / len(v) * 1000, 3),
        }
        for k, v in sorted(items.items())
        if v
    ]


def reset_timings() -> None:
    with _timings_lock:
        TIMINGS.clear()


def logged(func):
    """Log every call and every exception (the exception is re-raised)."""

    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        log.debug("call %s args=%r kwargs=%r", func.__qualname__, args, kwargs)
        try:
            result = func(*args, **kwargs)
        except Exception:
            log.exception("%s failed", func.__qualname__)
            raise
        log.debug("%s returned %r", func.__qualname__, result)
        return result

    return wrapper


def memoize(maxsize: int = 128):
    """Thread-safe LRU cache.

    Like functools.lru_cache, but written by hand to show how it works:
    an OrderedDict keeps the most recently used keys at the end, and the
    oldest key is dropped when the cache is full.
    Arguments must be hashable.
    """

    def decorate(func):
        cache: OrderedDict = OrderedDict()
        lock = threading.Lock()
        stats = {"hits": 0, "misses": 0}

        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            key = (args, tuple(sorted(kwargs.items())))
            with lock:
                if key in cache:
                    cache.move_to_end(key)
                    stats["hits"] += 1
                    return cache[key]
                stats["misses"] += 1
            # Compute outside the lock so slow calls do not block other threads.
            value = func(*args, **kwargs)
            with lock:
                cache[key] = value
                cache.move_to_end(key)
                while len(cache) > maxsize:
                    cache.popitem(last=False)
            return value

        def cache_info() -> dict:
            with lock:
                return {**stats, "size": len(cache), "maxsize": maxsize}

        def cache_clear() -> None:
            with lock:
                cache.clear()
                stats["hits"] = stats["misses"] = 0

        wrapper.cache_info = cache_info
        wrapper.cache_clear = cache_clear
        return wrapper

    return decorate


def rate_limited(min_interval: float):
    """Allow at most one call every `min_interval` seconds (callers wait their turn).

    Used by the scraper so we never send requests to a website too quickly.
    """

    def decorate(func):
        lock = threading.Lock()
        last = [0.0]  # list so the inner function can change it

        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            with lock:
                wait = last[0] + min_interval - time.monotonic()
                if wait > 0:
                    time.sleep(wait)
                last[0] = time.monotonic()
            return func(*args, **kwargs)

        return wrapper

    return decorate
