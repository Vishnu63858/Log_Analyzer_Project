"""Report exporters: CSV and JSON."""

from __future__ import annotations

import csv
import json
import logging
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from pathlib import Path

from .exceptions import ExportError
from .models import AnalysisResult

logger = logging.getLogger("log_analyzer.exporter")


class ReportExporter(ABC):
    """Interface for report exporters."""

    @abstractmethod
    def export(self, result: AnalysisResult, output_path: str | Path) -> Path:
        """Write `result` to `output_path` and return the resolved Path."""
        raise NotImplementedError


class CSVExporter(ReportExporter):
    """Exports a flat, spreadsheet-friendly CSV summary.

    The CSV uses a `section` column so multiple heterogeneous tables
    (level counts, top errors, requests/minute, exec stats) can live in one
    file while still being easy to filter/pivot in Excel/Sheets.
    """

    def export(self, result: AnalysisResult, output_path: str | Path) -> Path:
        path = Path(output_path)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("w", newline="", encoding="utf-8") as fh:
                writer = csv.writer(fh)
                writer.writerow(["section", "key", "value"])

                writer.writerow(["summary", "total_lines", result.total_lines])
                writer.writerow(["summary", "parsed_lines", result.parsed_lines])
                writer.writerow(["summary", "unparsed_lines", result.unparsed_lines])
                writer.writerow(["summary", "processing_seconds", result.processing_seconds])
                writer.writerow(["summary", "files_processed", len(result.files_processed)])

                for level, count in sorted(result.level_counts.items()):
                    writer.writerow(["level_count", level, count])

                for rank, (message, count) in enumerate(result.top_errors, start=1):
                    writer.writerow(["top_error", f"#{rank}: {message}", count])

                for minute, count in result.requests_per_minute.items():
                    writer.writerow(["requests_per_minute", minute, count])

                for key, value in result.execution_time_stats.items():
                    writer.writerow(["execution_time_stats", key, value])

            logger.info("CSV report written to %s", path)
            return path
        except OSError as exc:
            raise ExportError(f"Failed to write CSV report to {path}: {exc}") from exc


class JSONExporter(ReportExporter):
    """Exports the full analysis result as a structured JSON summary."""

    def export(self, result: AnalysisResult, output_path: str | Path) -> Path:
        path = Path(output_path)
        payload = {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "summary": {
                "total_lines": result.total_lines,
                "parsed_lines": result.parsed_lines,
                "unparsed_lines": result.unparsed_lines,
                "processing_seconds": result.processing_seconds,
                "files_processed": result.files_processed,
            },
            "level_counts": result.level_counts,
            "top_errors": [
                {"rank": i, "message": msg, "count": count}
                for i, (msg, count) in enumerate(result.top_errors, start=1)
            ],
            "requests_per_minute": result.requests_per_minute,
            "execution_time_stats": result.execution_time_stats,
        }
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("w", encoding="utf-8") as fh:
                json.dump(payload, fh, indent=2, default=str)
            logger.info("JSON report written to %s", path)
            return path
        except (OSError, TypeError) as exc:
            raise ExportError(f"Failed to write JSON report to {path}: {exc}") from exc
