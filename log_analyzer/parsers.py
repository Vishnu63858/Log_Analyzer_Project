"""Log line parsers.

Each parser implements the `LogLineParser` interface and knows how to
recognize and parse exactly one log format. `CompositeLogParser` tries each
registered parser in turn (fastest / most specific first) and returns the
first successful match, which lets `LogAnalyzer` transparently handle a
directory containing a mix of formats.

Adding a new format only requires writing one new class and registering it.
"""

from __future__ import annotations

import json
import re
from abc import ABC, abstractmethod
from datetime import datetime
from typing import Optional

from .models import LogEntry, LogLevel


class LogLineParser(ABC):
    """Interface for a single log-format parser."""

    name: str = "base"

    @abstractmethod
    def parse(self, line: str, source_file: str, line_number: int) -> Optional[LogEntry]:
        """Attempt to parse a single line.

        Returns:
            A LogEntry if this parser recognizes the line's format,
            otherwise None (so the composite parser can try the next one).
        """
        raise NotImplementedError


class StandardAppLogParser(LogLineParser):
    """Parses application-style logs, e.g.:

    2026-06-30 12:34:56,789 - ERROR - auth.service - Failed login for user 'bob'
    2026-06-30 12:34:57,001 - INFO - db.pool - Connection acquired in 12ms
    """

    name = "standard_app_log"

    _PATTERN = re.compile(
        r"^(?P<timestamp>\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}(?:[,.]\d+)?)"
        r"\s*-\s*(?P<level>[A-Z]+)\s*-\s*(?P<module>[\w.\-]+)\s*-\s*(?P<message>.*)$"
    )
    _TIMESTAMP_FORMATS = ("%Y-%m-%d %H:%M:%S,%f", "%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%d %H:%M:%S")
    # Deliberately narrow: only "took/completed/executed in Nms" phrasing
    # counts as an execution-time sample. A broader "\dms\b" pattern would
    # also match unrelated numbers embedded in messages (e.g. "timeout
    # after 30000ms"), which describe a threshold, not a measured duration,
    # and would silently pollute the execution-time statistics.
    _EXEC_TIME_RE = re.compile(
        r"\b(?:took|completed in|executed in|finished in|ran in)\s+(?P<value>\d+(?:\.\d+)?)\s*ms\b",
        re.IGNORECASE,
    )

    def parse(self, line: str, source_file: str, line_number: int) -> Optional[LogEntry]:
        match = self._PATTERN.match(line.strip())
        if not match:
            return None

        ts_raw = match.group("timestamp").replace("T", " ")
        timestamp = _try_parse_timestamp(ts_raw, self._TIMESTAMP_FORMATS)
        level = LogLevel.from_string(match.group("level"))
        message = match.group("message").strip()

        exec_match = self._EXEC_TIME_RE.search(message)
        response_time_ms = float(exec_match.group("value")) if exec_match else None

        return LogEntry(
            timestamp=timestamp,
            level=level,
            message=message,
            source_file=source_file,
            line_number=line_number,
            response_time_ms=response_time_ms,
            is_request=False,
            raw=line,
        )


class AccessLogParser(LogLineParser):
    """Parses Apache/Nginx "combined"-style access logs, e.g.:

    127.0.0.1 - - [30/Jun/2026:12:34:56 +0000] "GET /api/users HTTP/1.1" 200 1234 0.045
    """

    name = "access_log"

    _PATTERN = re.compile(
        r'^(?P<ip>\S+)\s+\S+\s+\S+\s+'
        r'\[(?P<timestamp>[^\]]+)\]\s+'
        r'"(?P<method>[A-Z]+)\s+(?P<path>\S+)\s+HTTP/[\d.]+"\s+'
        r'(?P<status>\d{3})\s+(?P<size>\d+|-)'
        r'(?:\s+(?P<resptime>[\d.]+))?'
    )
    _TIMESTAMP_FORMAT = "%d/%b/%Y:%H:%M:%S %z"

    def parse(self, line: str, source_file: str, line_number: int) -> Optional[LogEntry]:
        match = self._PATTERN.match(line.strip())
        if not match:
            return None

        timestamp = _try_parse_timestamp(match.group("timestamp"), (self._TIMESTAMP_FORMAT,))
        status = int(match.group("status"))
        level = LogLevel.ERROR if status >= 500 else (
            LogLevel.WARNING if status >= 400 else LogLevel.INFO
        )
        message = f'{match.group("method")} {match.group("path")} -> {status}'

        resptime_raw = match.group("resptime")
        response_time_ms: Optional[float] = None
        if resptime_raw is not None:
            # Nginx/Apache often log seconds with a fractional value; treat
            # small values (<20) as seconds and convert to ms, otherwise
            # assume the value is already milliseconds.
            value = float(resptime_raw)
            response_time_ms = value * 1000 if value < 20 else value

        return LogEntry(
            timestamp=timestamp,
            level=level,
            message=message,
            source_file=source_file,
            line_number=line_number,
            response_time_ms=response_time_ms,
            is_request=True,
            raw=line,
        )


class JsonLogParser(LogLineParser):
    """Parses newline-delimited JSON logs, e.g.:

    {"timestamp": "2026-06-30T12:34:56", "level": "ERROR", "message": "Timeout", "duration_ms": 230}
    """

    name = "json_log"
    _TIMESTAMP_FORMATS = (
        "%Y-%m-%dT%H:%M:%S.%f",
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%d %H:%M:%S.%f",
        "%Y-%m-%d %H:%M:%S",
    )

    def parse(self, line: str, source_file: str, line_number: int) -> Optional[LogEntry]:
        stripped = line.strip()
        if not stripped.startswith("{") or not stripped.endswith("}"):
            return None
        try:
            data = json.loads(stripped)
        except json.JSONDecodeError:
            return None
        if not isinstance(data, dict):
            return None

        ts_raw = str(data.get("timestamp", ""))
        timestamp = _try_parse_timestamp(ts_raw.replace("Z", ""), self._TIMESTAMP_FORMATS)
        level = LogLevel.from_string(str(data.get("level", "")))
        message = str(data.get("message", "")).strip()
        response_time_ms = data.get("duration_ms") or data.get("response_time_ms")
        try:
            response_time_ms = float(response_time_ms) if response_time_ms is not None else None
        except (TypeError, ValueError):
            response_time_ms = None

        return LogEntry(
            timestamp=timestamp,
            level=level,
            message=message,
            source_file=source_file,
            line_number=line_number,
            response_time_ms=response_time_ms,
            is_request=bool(data.get("path") or data.get("endpoint")),
            raw=line,
        )


class CompositeLogParser:
    """Tries each registered parser in order; returns the first match.

    Unparsable lines are not fatal: the caller decides whether to log/skip
    them or raise LogParsingError in strict mode.
    """

    def __init__(self, parsers: Optional[list[LogLineParser]] = None):
        self.parsers: list[LogLineParser] = parsers or [
            JsonLogParser(),
            StandardAppLogParser(),
            AccessLogParser(),
        ]

    def parse_line(self, line: str, source_file: str, line_number: int) -> Optional[LogEntry]:
        if not line.strip():
            return None
        for parser in self.parsers:
            entry = parser.parse(line, source_file, line_number)
            if entry is not None:
                return entry
        return None


def _try_parse_timestamp(raw: str, formats: tuple[str, ...]) -> Optional[datetime]:
    for fmt in formats:
        try:
            return datetime.strptime(raw, fmt)
        except ValueError:
            continue
    return None
