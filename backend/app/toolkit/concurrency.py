"""Threading, thread synchronization and race conditions.

1. ThreadedBatchAnalyzer: producer/consumer. Paths go into a Queue, N worker
   threads take them out and analyse them; results are stored under a Lock.

2. Race condition: UnsafeTally and SafeTally count photos per quality class.
   Both do "read the value, then write value + 1". Without a lock, two
   threads can read the same old value and one update is lost.
   race_demo() shows lost updates; forced_lost_update() makes it happen
   every time by holding both threads between the read and the write.
"""
import logging
import queue
import threading
import time
from collections.abc import Callable, Iterable
from pathlib import Path

from app.services.analysis import classify
from app.toolkit.analyzers import run_plugins

log = logging.getLogger("app.toolkit")

_STOP = object()  # sentinel: tells a worker thread to finish


class ThreadedBatchAnalyzer:
    """Analyse many photos with a pool of worker threads fed by a Queue."""

    def __init__(self, workers: int = 4, job: Callable[[str], dict] = run_plugins) -> None:
        if workers < 1:
            raise ValueError("workers must be at least 1")
        self.workers = workers
        self.job = job
        self._tasks: queue.Queue = queue.Queue()
        self._lock = threading.Lock()
        self.results: dict[str, dict] = {}
        self.errors: dict[str, str] = {}
        self.processed = 0  # changed only under self._lock

    def _worker(self) -> None:
        while True:
            path = self._tasks.get()
            try:
                if path is _STOP:
                    return
                try:
                    result = self.job(path)
                    with self._lock:
                        self.results[path] = result
                except Exception as exc:  # one bad photo must not stop the batch
                    log.warning("Analysis failed for %s: %s", path, exc)
                    with self._lock:
                        self.errors[path] = str(exc) or exc.__class__.__name__
                with self._lock:
                    self.processed += 1
            finally:
                self._tasks.task_done()

    def run(self, paths: Iterable[str | Path]) -> dict[str, dict]:
        paths = [str(p) for p in paths]
        threads = [
            threading.Thread(target=self._worker, name=f"analyzer-{i}", daemon=True)
            for i in range(self.workers)
        ]
        for t in threads:
            t.start()
        for p in paths:  # producer
            self._tasks.put(p)
        for _ in threads:  # one stop signal per worker
            self._tasks.put(_STOP)
        self._tasks.join()  # wait until every item has been handled
        for t in threads:
            t.join()
        return dict(self.results)


# --------------------------------------------------------------------------
# Race condition
# --------------------------------------------------------------------------
class UnsafeTally:
    """Counts photos per quality class WITHOUT a lock (wrong on purpose)."""

    def __init__(self) -> None:
        self.counts = {"good": 0, "medium": 0, "bad": 0}

    def _between_read_and_write(self) -> None:
        # Lets other threads run here, as real work (a database call, logging) would.
        time.sleep(0)

    def add(self, quality_class: str) -> None:
        current = self.counts[quality_class]  # 1. read
        self._between_read_and_write()  #        another thread may read the same value now
        self.counts[quality_class] = current + 1  # 2. write (may overwrite the other update)

    def add_score(self, score: float) -> None:
        self.add(classify(score))

    @property
    def total(self) -> int:
        return sum(self.counts.values())


class SafeTally(UnsafeTally):
    """Same code, but read and write happen together under a Lock."""

    def __init__(self) -> None:
        super().__init__()
        self._lock = threading.Lock()

    def add(self, quality_class: str) -> None:
        with self._lock:  # only one thread at a time between read and write
            super().add(quality_class)


def race_demo(threads: int = 8, per_thread: int = 2000) -> dict:
    """Run both tallies with the same load and report expected vs counted totals."""

    def hammer(tally: UnsafeTally) -> None:
        for i in range(per_thread):
            tally.add_score((i * 37) % 101)

    report = {"expected": threads * per_thread}
    for name, tally in (("unsafe", UnsafeTally()), ("safe", SafeTally())):
        workers = [threading.Thread(target=hammer, args=(tally,)) for _ in range(threads)]
        start = time.perf_counter()
        for w in workers:
            w.start()
        for w in workers:
            w.join()
        report[name] = {
            "counted": tally.total,
            "lost_updates": report["expected"] - tally.total,
            "seconds": round(time.perf_counter() - start, 3),
        }
    return report


def forced_lost_update(tally_cls: type[UnsafeTally] = UnsafeTally) -> int:
    """Two threads each add one 'good' photo; returns the final count (correct is 2).

    A Barrier holds both threads right after their read, so with UnsafeTally both
    read 0 and both write 1: one update is lost every time. With SafeTally the
    second thread cannot read until the first has written, so the result is 2.
    """
    barrier = threading.Barrier(2, timeout=0.5)

    class Instrumented(tally_cls):  # type: ignore[valid-type, misc]
        def _between_read_and_write(self) -> None:
            try:
                barrier.wait()  # wait until the other thread has also read
            except threading.BrokenBarrierError:
                pass  # SafeTally: the other thread is blocked by the lock, go on

    tally = Instrumented()
    workers = [threading.Thread(target=tally.add, args=("good",)) for _ in range(2)]
    for w in workers:
        w.start()
    for w in workers:
        w.join()
    return tally.counts["good"]
