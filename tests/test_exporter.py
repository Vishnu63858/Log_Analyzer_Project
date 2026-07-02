import csv
import json
import tempfile
import unittest
from pathlib import Path

from log_analyzer.dashboard import ConsoleDashboard
from log_analyzer.exporter import CSVExporter, JSONExporter
from log_analyzer.models import AnalysisResult


def make_sample_result() -> AnalysisResult:
    return AnalysisResult(
        total_lines=100,
        parsed_lines=95,
        unparsed_lines=5,
        level_counts={"ERROR": 10, "WARNING": 20, "INFO": 65},
        top_errors=[("Timeout error", 6), ("Auth failed", 4)],
        requests_per_minute={"2026-06-30 08:00": 12, "2026-06-30 08:01": 8},
        execution_time_stats={"count": 50, "mean_ms": 120.5, "stdev_ms": 30.2, "min_ms": 5.0, "max_ms": 900.0},
        files_processed=["a.log", "b.log"],
        processing_seconds=0.1234,
    )


class TestCSVExporter(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp_dir.cleanup)

    def test_export_creates_readable_csv(self):
        result = make_sample_result()
        out_path = Path(self.tmp_dir.name) / "report.csv"
        CSVExporter().export(result, out_path)

        self.assertTrue(out_path.exists())
        with out_path.open() as fh:
            rows = list(csv.reader(fh))

        self.assertEqual(rows[0], ["section", "key", "value"])
        sections = {row[0] for row in rows[1:]}
        self.assertIn("summary", sections)
        self.assertIn("level_count", sections)
        self.assertIn("top_error", sections)
        self.assertIn("requests_per_minute", sections)
        self.assertIn("execution_time_stats", sections)

    def test_export_creates_parent_dirs(self):
        result = make_sample_result()
        out_path = Path(self.tmp_dir.name) / "nested" / "dir" / "report.csv"
        CSVExporter().export(result, out_path)
        self.assertTrue(out_path.exists())


class TestJSONExporter(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp_dir.cleanup)

    def test_export_creates_valid_json(self):
        result = make_sample_result()
        out_path = Path(self.tmp_dir.name) / "summary.json"
        JSONExporter().export(result, out_path)

        with out_path.open() as fh:
            data = json.load(fh)

        self.assertEqual(data["summary"]["total_lines"], 100)
        self.assertEqual(data["level_counts"]["ERROR"], 10)
        self.assertEqual(len(data["top_errors"]), 2)
        self.assertEqual(data["top_errors"][0]["message"], "Timeout error")
        self.assertEqual(data["execution_time_stats"]["mean_ms"], 120.5)


class TestConsoleDashboard(unittest.TestCase):
    def test_render_contains_key_sections(self):
        result = make_sample_result()
        output = ConsoleDashboard(result).render()
        self.assertIn("LOG FILE ANALYZER - DASHBOARD", output)
        self.assertIn("LEVEL COUNTS", output)
        self.assertIn("TOP 2 ERRORS", output)
        self.assertIn("REQUESTS PER MINUTE", output)
        self.assertIn("EXECUTION TIME STATISTICS", output)
        self.assertIn("Timeout error", output)

    def test_render_handles_empty_result(self):
        empty = AnalysisResult()
        output = ConsoleDashboard(empty).render()
        self.assertIn("no errors found", output)
        self.assertIn("no request-style log entries found", output)
        self.assertIn("no timing data found", output)


if __name__ == "__main__":
    unittest.main()
