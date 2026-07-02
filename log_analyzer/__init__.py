"""
log_analyzer
============

A scalable, multi-format log file analyzer.

Public API:
    - LogAnalyzer: main orchestration class
    - LogLevel, LogEntry: core data models
    - CSVExporter, JSONExporter: report exporters
    - ConsoleDashboard: terminal dashboard renderer
"""

from .models import LogLevel, LogEntry, AnalysisResult
from .analyzer import LogAnalyzer
from .exporter import CSVExporter, JSONExporter
from .dashboard import ConsoleDashboard
from .exceptions import (
    LogAnalyzerError,
    LogFileNotFoundError,
    LogParsingError,
    UnsupportedFormatError,
    ExportError,
)

__version__ = "1.0.0"

__all__ = [
    "LogAnalyzer",
    "LogLevel",
    "LogEntry",
    "AnalysisResult",
    "CSVExporter",
    "JSONExporter",
    "ConsoleDashboard",
    "LogAnalyzerError",
    "LogFileNotFoundError",
    "LogParsingError",
    "UnsupportedFormatError",
    "ExportError",
]
