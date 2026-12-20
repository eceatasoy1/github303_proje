from app.toolkit import benchmark
from app.toolkit.parallel import analyze_in_processes, analyze_sequential
from tests.conftest import FIXTURES

PATHS = [str(FIXTURES / n) for n in ("sharp.jpg", "blurred.jpg", "dark.jpg")]


def test_processes_give_the_same_results_as_sequential():
    assert analyze_in_processes(PATHS, processes=2) == analyze_sequential(PATHS)


def test_processes_skip_bad_files_and_handle_empty_input(tmp_path):
    bad = tmp_path / "x.jpg"
    bad.write_bytes(b"nope")
    assert set(analyze_in_processes(PATHS + [str(bad)], processes=2)) == set(PATHS)
    assert analyze_in_processes([], processes=2) == {}


def test_compare_reports_speedup_and_agreement():
    rows = benchmark.compare("t", {"a": lambda: 1, "b": lambda: 1}, repeat=2)
    assert [r["method"] for r in rows] == ["a", "b"]
    assert all(r["same_result"] for r in rows)
    assert max(r["speedup"] for r in rows) >= 1
    rows = benchmark.compare("t", {"a": lambda: 1, "b": lambda: 2}, repeat=1)
    assert not rows[0]["same_result"]


def test_sorting_and_search_benchmarks_agree():
    rows = benchmark.benchmark_sorting(n=500, repeat=1) + benchmark.benchmark_search(n=5000, repeat=1)
    assert len(rows) == 5 and all(r["same_result"] for r in rows)
    assert "binary search" in benchmark.summary(rows) or "linear" in benchmark.summary(rows)


def test_analysis_benchmark_agrees():
    rows = benchmark.benchmark_analysis(benchmark.image_paths(FIXTURES), workers=2)
    assert [r["method"] for r in rows] == ["sequential", "threads (2)", "processes (2)"]
    assert all(r["same_result"] for r in rows)
    assert "analyse 3 photos" in benchmark.format_table(rows)
