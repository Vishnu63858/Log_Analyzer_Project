import unittest

from log_analyzer.models import LogLevel
from log_analyzer.parsers import (
    AccessLogParser,
    CompositeLogParser,
    JsonLogParser,
    StandardAppLogParser,
)


class TestStandardAppLogParser(unittest.TestCase):
    def setUp(self):
        self.parser = StandardAppLogParser()

    def test_parses_valid_line(self):
        line = "2026-06-30 08:00:02,669 - ERROR - auth.service - Failed login for user 'bob'"
        entry = self.parser.parse(line, "app.log", 1)
        self.assertIsNotNone(entry)
        self.assertEqual(entry.level, LogLevel.ERROR)
        self.assertEqual(entry.message, "Failed login for user 'bob'")
        self.assertEqual(entry.timestamp.year, 2026)
        self.assertEqual(entry.timestamp.minute, 0)

    def test_extracts_execution_time_in_ms(self):
        line = "2026-06-30 08:00:02,669 - INFO - db.pool - Query executed in 42ms"
        entry = self.parser.parse(line, "app.log", 1)
        self.assertEqual(entry.response_time_ms, 42.0)

    def test_normalizes_warn_alias(self):
        line = "2026-06-30 08:00:02,669 - WARN - cache - low disk"
        entry = self.parser.parse(line, "app.log", 1)
        self.assertEqual(entry.level, LogLevel.WARNING)

    def test_rejects_non_matching_line(self):
        line = "this is not a log line at all"
        self.assertIsNone(self.parser.parse(line, "app.log", 1))


class TestAccessLogParser(unittest.TestCase):
    def setUp(self):
        self.parser = AccessLogParser()

    def test_parses_valid_access_line(self):
        line = '10.0.0.1 - - [30/Jun/2026:08:00:01 +0000] "GET /api/users HTTP/1.1" 200 1234 0.045'
        entry = self.parser.parse(line, "access.log", 1)
        self.assertIsNotNone(entry)
        self.assertTrue(entry.is_request)
        self.assertEqual(entry.level, LogLevel.INFO)
        self.assertAlmostEqual(entry.response_time_ms, 45.0)

    def test_5xx_status_is_error_level(self):
        line = '10.0.0.1 - - [30/Jun/2026:08:00:01 +0000] "GET /api/users HTTP/1.1" 503 100 0.5'
        entry = self.parser.parse(line, "access.log", 1)
        self.assertEqual(entry.level, LogLevel.ERROR)

    def test_4xx_status_is_warning_level(self):
        line = '10.0.0.1 - - [30/Jun/2026:08:00:01 +0000] "GET /api/users HTTP/1.1" 404 100 0.1'
        entry = self.parser.parse(line, "access.log", 1)
        self.assertEqual(entry.level, LogLevel.WARNING)

    def test_rejects_non_matching_line(self):
        line = "2026-06-30 08:00:02,669 - ERROR - auth.service - not an access log"
        self.assertIsNone(self.parser.parse(line, "access.log", 1))


class TestJsonLogParser(unittest.TestCase):
    def setUp(self):
        self.parser = JsonLogParser()

    def test_parses_valid_json_line(self):
        line = '{"timestamp": "2026-06-30T08:00:02", "level": "ERROR", "message": "boom", "duration_ms": 12.5}'
        entry = self.parser.parse(line, "svc.jsonl", 1)
        self.assertIsNotNone(entry)
        self.assertEqual(entry.level, LogLevel.ERROR)
        self.assertEqual(entry.message, "boom")
        self.assertEqual(entry.response_time_ms, 12.5)

    def test_rejects_invalid_json(self):
        line = "{not valid json}"
        self.assertIsNone(self.parser.parse(line, "svc.jsonl", 1))

    def test_rejects_non_json_line(self):
        line = "plain text line"
        self.assertIsNone(self.parser.parse(line, "svc.jsonl", 1))

    def test_is_request_when_path_present(self):
        line = '{"timestamp": "2026-06-30T08:00:02", "level": "INFO", "message": "ok", "path": "/api/x"}'
        entry = self.parser.parse(line, "svc.jsonl", 1)
        self.assertTrue(entry.is_request)


class TestCompositeLogParser(unittest.TestCase):
    def setUp(self):
        self.parser = CompositeLogParser()

    def test_dispatches_to_correct_format(self):
        lines = [
            "2026-06-30 08:00:02,669 - ERROR - auth.service - Failed login",
            '10.0.0.1 - - [30/Jun/2026:08:00:01 +0000] "GET / HTTP/1.1" 200 100 0.02',
            '{"timestamp": "2026-06-30T08:00:02", "level": "INFO", "message": "ok"}',
        ]
        for line in lines:
            with self.subTest(line=line):
                self.assertIsNotNone(self.parser.parse_line(line, "mixed.log", 1))

    def test_returns_none_for_empty_line(self):
        self.assertIsNone(self.parser.parse_line("", "mixed.log", 1))
        self.assertIsNone(self.parser.parse_line("   ", "mixed.log", 1))

    def test_returns_none_for_garbage(self):
        self.assertIsNone(self.parser.parse_line("###garbage###", "mixed.log", 1))


if __name__ == "__main__":
    unittest.main()
