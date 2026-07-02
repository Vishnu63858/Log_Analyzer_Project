import tempfile
import unittest
from pathlib import Path

from log_analyzer.analyzer import LogAnalyzer
from log_analyzer.exceptions import LogFileNotFoundError
from log_analyzer.worker import process_file


SAMPLE_APP_LOG = """\
2026-06-30 08:00:00,000 - INFO - auth.service - User login successful
2026-06-30 08:00:01,000 - ERROR - db.pool - Database connection timeout after 30000ms
2026-06-30 08:00:02,000 - ERROR - db.pool - Database connection timeout after 30000ms
2026-06-30 08:00:03,000 - WARNING - cache.manager - Cache miss ratio exceeds threshold
this is a corrupted line that should not parse
2026-06-30 08:00:04,000 - INFO - order.service - Job completed in 120ms
"""

SAMPLE_ACCESS_LOG = (
    '10.0.0.1 - - [30/Jun/2026:08:00:00 +0000] "GET /api/x HTTP/1.1" 200 100 0.100\n'
    '10.0.0.1 - - [30/Jun/2026:08:00:15 +0000] "GET /api/x HTTP/1.1" 500 100 0.200\n'
    '10.0.0.1 - - [30/Jun/2026:08:01:05 +0000] "GET /api/x HTTP/1.1" 200 100 0.050\n'
)


class TestProcessFile(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp_dir.cleanup)

    def _write(self, name: str, content: str) -> Path:
        path = Path(self.tmp_dir.name) / name
        path.write_text(content)
        return path

    def test_counts_lines_and_levels(self):
        path = self._write("app.log", SAMPLE_APP_LOG)
        stats = process_file(str(path))
        self.assertEqual(stats.total_lines, 6)
        self.assertEqual(stats.parsed_lines, 5)
        self.assertEqual(stats.unparsed_lines, 1)
        self.assertEqual(stats.level_counts["ERROR"], 2)
        self.assertEqual(stats.level_counts["WARNING"], 1)
        self.assertEqual(stats.level_counts["INFO"], 2)

    def test_error_message_counts(self):
        path = self._write("app.log", SAMPLE_APP_LOG)
        stats = process_file(str(path))
        self.assertEqual(
            stats.error_message_counts["Database connection timeout after 30000ms"], 2
        )

    def test_execution_time_aggregation(self):
        path = self._write("app.log", SAMPLE_APP_LOG)
        stats = process_file(str(path))
        self.assertEqual(stats.exec_count, 1)
        self.assertEqual(stats.exec_sum, 120.0)

    def test_requests_per_minute_bucketing(self):
        path = self._write("access.log", SAMPLE_ACCESS_LOG)
        stats = process_file(str(path))
        self.assertEqual(stats.requests_per_minute["2026-06-30 08:00"], 2)
        self.assertEqual(stats.requests_per_minute["2026-06-30 08:01"], 1)

    def test_missing_file_sets_error_not_raise(self):
        stats = process_file(str(Path(self.tmp_dir.name) / "does_not_exist.log"))
        self.assertIsNotNone(stats.error)
        self.assertEqual(stats.total_lines, 0)


class TestLogAnalyzer(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp_dir.cleanup)
        self.log_dir = Path(self.tmp_dir.name)
        (self.log_dir / "app.log").write_text(SAMPLE_APP_LOG)
        (self.log_dir / "access.log").write_text(SAMPLE_ACCESS_LOG)

    def test_discover_files_finds_expected_extensions(self):
        analyzer = LogAnalyzer(self.log_dir, use_multiprocessing=False)
        files = analyzer.discover_files()
        names = sorted(f.name for f in files)
        self.assertEqual(names, ["access.log", "app.log"])

    def test_discover_raises_for_missing_dir(self):
        analyzer = LogAnalyzer(self.log_dir / "nope", use_multiprocessing=False)
        with self.assertRaises(LogFileNotFoundError):
            analyzer.discover_files()

    def test_analyze_merges_multi_file_stats(self):
        # use_multiprocessing=False -> ThreadPoolExecutor, avoids process-pool
        # overhead/pickling quirks inside a test runner.
        analyzer = LogAnalyzer(self.log_dir, use_multiprocessing=False, top_n_errors=5)
        result = analyzer.analyze()

        self.assertEqual(len(result.files_processed), 2)
        self.assertEqual(result.total_lines, 6 + 3)
        # 2 ERROR lines from app.log + 1 HTTP 500 in access.log (correctly
        # classified as ERROR level by AccessLogParser) = 3
        self.assertEqual(result.level_counts.get("ERROR"), 3)
        self.assertEqual(result.requests_per_minute.get("2026-06-30 08:00"), 2)
        # 1 sample from app.log ("Job completed in 120ms") + 3 access-log
        # requests (each access log line carries its own response time)
        self.assertEqual(result.execution_time_stats["count"], 4)
        self.assertGreaterEqual(len(result.top_errors), 1)
        self.assertEqual(result.top_errors[0][1], 2)  # most frequent error count

    def test_analyze_with_multiprocessing(self):
        analyzer = LogAnalyzer(self.log_dir, use_multiprocessing=True, max_workers=2)
        result = analyzer.analyze()
        self.assertEqual(result.total_lines, 9)

    def test_empty_directory_returns_zeroed_result(self):
        empty_dir = Path(self.tmp_dir.name) / "empty"
        empty_dir.mkdir()
        analyzer = LogAnalyzer(empty_dir, use_multiprocessing=False)
        result = analyzer.analyze()
        self.assertEqual(result.total_lines, 0)
        self.assertEqual(result.top_errors, [])


if __name__ == "__main__":
    unittest.main()
