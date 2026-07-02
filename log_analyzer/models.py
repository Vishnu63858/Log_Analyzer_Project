"""Core data models used throughout log_analyzer."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Optional


class LogLevel(Enum):
    """Normalized severity levels.

    Different log formats spell these differently (e.g. "WARN" vs
    "WARNING"); parsers are responsible for normalizing into this enum.
    """

    ERROR = "ERROR"
    WARNING = "WARNING"
    INFO = "INFO"
    DEBUG = "DEBUG"
    CRITICAL = "CRITICAL"
    UNKNOWN = "UNKNOWN"

    @classmethod
    def from_string(cls, raw: str) -> "LogLevel":
        """Best-effort mapping of a raw level token to a LogLevel."""
        if not raw:
            return cls.UNKNOWN
        normalized = raw.strip().upper()
        aliases = {
            "WARN": "WARNING",
            "ERR": "ERROR",
            "FATAL": "CRITICAL",
            "CRIT": "CRITICAL",
        }
        normalized = aliases.get(normalized, normalized)
        try:
            return cls(normalized)
        except ValueError:
            return cls.UNKNOWN


@dataclass(slots=True)
class LogEntry:
    """A single normalized log record, regardless of source format.

    Attributes:
        timestamp: Parsed timestamp of the event, if one could be found.
        level: Normalized severity level.
        message: Free-text message / error text / request line.
        source_file: Path of the file this entry came from.
        line_number: 1-indexed line number within source_file.
        response_time_ms: Execution/response time in milliseconds, if present.
        is_request: True if this entry represents an HTTP-style request
            (used for requests-per-minute calculations).
        raw: The original, unparsed line (kept for debugging/export).
    """

    timestamp: Optional[datetime]
    level: LogLevel
    message: str
    source_file: str
    line_number: int
    response_time_ms: Optional[float] = None
    is_request: bool = False
    raw: str = ""


@dataclass(slots=True)
class AnalysisResult:
    """Aggregated results of analyzing one or more log files."""

    total_lines: int = 0
    parsed_lines: int = 0
    unparsed_lines: int = 0
    level_counts: dict = field(default_factory=dict)
    top_errors: list = field(default_factory=list)
    requests_per_minute: dict = field(default_factory=dict)
    execution_time_stats: dict = field(default_factory=dict)
    files_processed: list = field(default_factory=list)
    processing_seconds: float = 0.0
