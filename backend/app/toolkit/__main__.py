"""Command line for the toolkit. Run from the backend folder:

    python -m app.toolkit plugins
    python -m app.toolkit analyze tests/fixtures --mode thread --workers 4
    python -m app.toolkit duplicates tests/fixtures --max-distance 6
    python -m app.toolkit race-demo
    python -m app.toolkit benchmark --folder tests/fixtures --csv benchmark.csv
    python -m app.toolkit export 1 --out event1.csv
    python -m app.toolkit venue "Çırağan Sarayı"
"""
import argparse
import json
import logging
import sys

from app.toolkit import algorithms, analyzers, benchmark, encoding
from app.toolkit.decorators import timing_summary


def cmd_plugins(_args) -> None:
    for name in analyzers.available():
        cls = analyzers.AnalyzerMeta.registry[name]
        print(f"{name:14} {cls.__name__}")


def cmd_analyze(args) -> None:
    from app.toolkit.concurrency import ThreadedBatchAnalyzer
    from app.toolkit.parallel import analyze_in_processes, analyze_sequential

    paths = benchmark.image_paths(args.folder)
    if args.mode == "thread":
        results = ThreadedBatchAnalyzer(args.workers).run(paths)
    elif args.mode == "process":
        results = analyze_in_processes(paths, args.workers)
    else:
        results = analyze_sequential(paths)
    rows = [results[str(p)] for p in paths if str(p) in results]
    print(json.dumps(rows, ensure_ascii=False, indent=2))
    print(f"\n{len(rows)}/{len(paths)} photos analysed ({args.mode})", file=sys.stderr)
    for row in timing_summary():
        print(f"{row['label']}: {row['calls']} calls, mean {row['mean_ms']} ms", file=sys.stderr)


def cmd_duplicates(args) -> None:
    paths = benchmark.image_paths(args.folder)
    hashes = {p.name: analyzers.run_plugins(p, ["dhash"])["dhash"] for p in paths}
    groups = algorithms.find_similar_groups(hashes, args.max_distance)
    print(f"{len(paths)} photos checked, {len(groups)} duplicate group(s)")
    for g in groups:
        print("  - " + ", ".join(map(str, g)))


def cmd_race(args) -> None:
    from app.toolkit.concurrency import SafeTally, UnsafeTally, forced_lost_update, race_demo

    report = race_demo(args.threads, args.per_thread)
    print(f"Expected total: {report['expected']}")
    for name in ("unsafe", "safe"):
        r = report[name]
        print(f"  {name:6} counted {r['counted']:>7}  lost {r['lost_updates']:>6}  ({r['seconds']} s)")
    print("\nForced interleaving (2 threads add 1 each, correct result is 2):")
    print(f"  UnsafeTally -> {forced_lost_update(UnsafeTally)}")
    print(f"  SafeTally   -> {forced_lost_update(SafeTally)}")


def cmd_benchmark(args) -> None:
    rows = benchmark.benchmark_sorting(args.n) + benchmark.benchmark_search()
    if args.folder:
        rows += benchmark.benchmark_analysis(benchmark.image_paths(args.folder), args.workers)
    print(benchmark.format_table(rows))
    print()
    print(benchmark.summary(rows))
    if args.csv:
        fields = list(rows[0])
        print(f"\nSaved to {encoding.write_csv(rows, args.csv, fields)}")


def cmd_export(args) -> None:
    from app import db

    db.init_db()
    with db.SessionLocal() as session:
        rows = encoding.photo_rows(session, args.event_id)
    if args.format == "json":
        text = encoding.to_json(rows)
        if args.out:
            with open(args.out, "w", encoding="utf-8") as f:
                f.write(text)
        else:
            print(text)
    elif args.out:
        print(f"{len(rows)} photos -> {encoding.write_csv(rows, args.out)}")
    else:
        print(encoding.to_csv(rows))


def cmd_venue(args) -> None:
    from app.toolkit.scraping import scrape_venue

    print(json.dumps(scrape_venue(args.name, args.lang).to_dict(), ensure_ascii=False, indent=2))


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m app.toolkit", description="Qever AI toolkit")
    sub = p.add_subparsers(dest="command", required=True)

    sub.add_parser("plugins", help="list analyzer plugins").set_defaults(func=cmd_plugins)

    a = sub.add_parser("analyze", help="analyse every image in a folder")
    a.add_argument("folder")
    a.add_argument("--mode", choices=["seq", "thread", "process"], default="thread")
    a.add_argument("--workers", type=int, default=4)
    a.set_defaults(func=cmd_analyze)

    d = sub.add_parser("duplicates", help="find near-duplicate images in a folder")
    d.add_argument("folder")
    d.add_argument("--max-distance", type=int, default=6)
    d.set_defaults(func=cmd_duplicates)

    r = sub.add_parser("race-demo", help="show a race condition and its fix")
    r.add_argument("--threads", type=int, default=8)
    r.add_argument("--per-thread", type=int, default=2000)
    r.set_defaults(func=cmd_race)

    b = sub.add_parser("benchmark", help="performance comparison")
    b.add_argument("--n", type=int, default=5000, help="records to sort")
    b.add_argument("--folder", help="image folder for the analysis benchmark")
    b.add_argument("--workers", type=int, default=4)
    b.add_argument("--csv", help="save the results to this CSV file")
    b.set_defaults(func=cmd_benchmark)

    e = sub.add_parser("export", help="export an event's photos from the database")
    e.add_argument("event_id", type=int)
    e.add_argument("--format", choices=["csv", "json"], default="csv")
    e.add_argument("--out")
    e.set_defaults(func=cmd_export)

    v = sub.add_parser("venue", help="look up a venue on Wikipedia")
    v.add_argument("name")
    v.add_argument("--lang", default="tr", choices=["tr", "en"])
    v.set_defaults(func=cmd_venue)
    return p


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    args = build_parser().parse_args(argv)
    try:
        args.func(args)
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":  # required for multiprocessing on macOS/Windows ("spawn")
    sys.exit(main())
