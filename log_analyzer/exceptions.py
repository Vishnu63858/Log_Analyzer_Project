"""Custom exception hierarchy for log_analyzer.

Keeping a dedicated exception hierarchy lets callers catch precisely the
failure modes they care about (missing files vs. parse errors vs. export
errors) instead of catching bare `Exception`.
"""

from __future__ import annotations


class LogAnalyzerError(Exception):
    """Base class for all exceptions raised by log_analyzer."""


class LogFileNotFoundError(LogAnalyzerError):
    """Raised when a log directory or file cannot be located."""


class LogParsingError(LogAnalyzerError):
    """Raised when a line cannot be parsed by any registered parser.

    This is intentionally *not* fatal by default -- the analyzer logs and
    skips unparsable lines -- but it is raised internally so callers who
    want strict mode can opt into it.
    """

    def __init__(self, line: str, file_path: str, line_number: int):
        self.line = line
        self.file_path = file_path
        self.line_number = line_number
        super().__init__(
            f"Could not parse line {line_number} in {file_path!r}: {line[:120]!r}"
        )


class UnsupportedFormatError(LogAnalyzerError):
    """Raised when an export format is requested that isn't supported."""


class ExportError(LogAnalyzerError):
    """Raised when writing a report (CSV/JSON) fails."""
