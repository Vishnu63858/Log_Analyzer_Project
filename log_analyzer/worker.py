"""Per-file worker used by LogAnalyzer's process pool.

Design notes on scalability
----------------------------
For large log files we never hold the full parsed file in memory. Each
worker streams its file line-by-line and folds results into running
aggregates (Counters + streaming mean/variance accumulators). Only these
small aggregates -- not individual LogEntry objects -- cross the process
boundary back to the parent, keeping IPC cost low regardless of file size.

This module must stay import-light and top-level-function-based because
ProcessPoolExecutor pickles the callable and its arguments.
"""

from __future__ import annotations

import logging
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from .models import LogLevel
from .parsers import CompositeLogParser

logger = logging.getLogger("log_analyzer.worker")


@dataclass
class PartialStats:
    """Aggregated, picklable statistics for a single file."""

    file_path: str
    total_lines: int = 0
    parsed_lines: int = 0
    unparsed_lines: int = 0
    level_counts: Counter = field(default_factory=Counter)
    error_message_counts: Counter = field(default_factory=Counter)
    requests_per_minute: Counter = field(default_factory=Counter)
    exec_count: int = 0
    exec_sum: float = 0.0
    exec_sum_sq: float = 0.0
    exec_min: float = float("inf")
    exec_max: float = float("-inf")
    error: str | None = None


def process_file(file_path: str, encoding: str = "utf-8") -> PartialStats:
    """Stream-parse a single log file and return aggregated stats.

    Runs inside a worker process (or the main thread in fallback mode).
    Never raises for per-line issues -- those are counted as
    `unparsed_lines`. A file-level failure (e.g. permission error) is
    captured in `PartialStats.error` rather than raised, so one bad file
    doesn't kill the whole batch.
    """
    stats = PartialStats(file_path=file_path)
    parser = CompositeLogParser()
    path = Path(file_path)

    try:
        with path.open("r", encoding=encoding, errors="replace") as fh:
            for line_number, line in enumerate(fh, start=1):
                if not line.strip():
                    continue
                stats.total_lines += 1
                entry = parser.parse_line(line, str(path), line_number)

                if entry is None:
                    stats.unparsed_lines += 1
                    continue

                stats.parsed_lines += 1
                stats.level_counts[entry.level.value] += 1

                if entry.level in (LogLevel.ERROR, LogLevel.CRITICAL):
                    stats.error_message_counts[entry.message] += 1

                if entry.is_request and entry.timestamp is not None:
                    minute_bucket = entry.timestamp.strftime("%Y-%m-%d %H:%M")
                    stats.requests_per_minute[minute_bucket] += 1

                if entry.response_time_ms is not None:
                    value = entry.response_time_ms
                    stats.exec_count += 1
                    stats.exec_sum += value
                    stats.exec_sum_sq += value * value
                    stats.exec_min = min(stats.exec_min, value)
                    stats.exec_max = max(stats.exec_max, value)

    except FileNotFoundError as exc:
        stats.error = f"File not found: {exc}"
    except PermissionError as exc:
        stats.error = f"Permission denied: {exc}"
    except UnicodeDecodeError as exc:
        stats.error = f"Encoding error: {exc}"
    except OSError as exc:
        stats.error = f"OS error reading file: {exc}"

    return stats
