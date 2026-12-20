"""Qever AI toolkit: the advanced-Python layer of the project.

It sits next to the existing backend and does not change any existing file.
It only imports from it (models, db, config, analysis helpers).

Course topic            -> module
----------------------------------------------------------------------
Python OOP              -> analyzers.py (PhotoImage, Analyzer classes), scraping.py (VenueInfo)
Data structures/algos   -> algorithms.py (merge/quick sort, binary search, heap top-k,
                           perceptual hash, union-find duplicate groups)
Performance comparison  -> benchmark.py
Decorators              -> decorators.py (@timed, @logged, @memoize, @rate_limited)
Metaclasses             -> analyzers.py (AnalyzerMeta registers plugins automatically)
Threading               -> concurrency.py (ThreadedBatchAnalyzer)
Thread synchronization  -> concurrency.py (Queue, Lock), decorators.py (Lock in caches)
Race condition          -> concurrency.py (UnsafeTally vs SafeTally, race_demo)
Multiprocessing         -> parallel.py (multiprocessing.Pool)
Data encoding           -> encoding.py (CSV with UTF-8 BOM, JSON, round trip)
Web scraping            -> scraping.py (robots.txt, allow-list, rate limit, BeautifulSoup)

Entry points:
    python -m app.toolkit --help                 command line
    uvicorn app.toolkit.server:app --port 8000   backend + toolkit endpoints
"""
