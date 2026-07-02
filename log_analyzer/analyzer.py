"""LogAnalyzer: orchestrates discovery, parallel parsing, and aggregation."""

from __future__ import annotations

import logging
import math
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Iterable, Optional

from .exceptions import LogFileNotFoundError
from .models import AnalysisResult
from .worker import PartialStats, process_file

logger = logging.getLogger("log_analyzer.analyzer")

DEFAULT_EXTENSIONS = (".log", ".txt", ".json", ".jsonl")


class LogAnalyzer:
    """Reads and analyzes a directory of log files, in parallel.

    Args:
        log_dir: Directory containing log files.
        extensions: Which file extensions to include.
        max_workers: Number of worker processes. Defaults to CPU count.
        use_multiprocessing: If True (default) use a ProcessPoolExecutor,
            which scales across CPU cores for CPU-bound regex parsing on
            large files. If False, fall back to threads (useful on
            platforms/tests where spawning processes is undesirable).
        top_n_errors: How many top error messages to report.
    """

    def __init__(
        self,
        log_dir: str | Path,
        extensions: Iterable[str] = DEFAULT_EXTENSIONS,
        max_workers: Optional[int] = None,
        use_multiprocessing: bool = True,
        top_n_errors: int = 10,
    ):
        self.log_dir = Path(log_dir)
        self.extensions = tuple(extensions)
        self.max_workers = max_workers
        self.use_multiprocessing = use_multiprocessing
        self.top_n_errors = top_n_errors

    def discover_files(self) -> list[Path]:
        """Find all log files under `log_dir` matching `extensions`."""
        if not self.log_dir.exists():
            raise LogFileNotFoundError(f"Log directory does not exist: {self.log_dir}")
        if not self.log_dir.is_dir():
            raise LogFileNotFoundError(f"Not a directory: {self.log_dir}")

        files = sorted(
            p for p in self.log_dir.rglob("*")
            if p.is_file() and p.suffix.lower() in self.extensions
        )
        if not files:
            logger.warning("No log files found in %s with extensions %s", self.log_dir, self.extensions)
        return files

    def analyze(self) -> AnalysisResult:
        """Discover, parse (in parallel), and aggregate all log files."""
        start = time.perf_counter()
        files = self.discover_files()

        partials: list[PartialStats] = []
        executor_cls = ProcessPoolExecutor if self.use_multiprocessing else ThreadPoolExecutor

        if files:
            with executor_cls(max_workers=self.max_workers) as executor:
                futures = {executor.submit(process_file, str(f)): f for f in files}
                for future in as_completed(futures):
                    file_path = futures[future]
                    try:
                        result = future.result()
                        if result.error:
                            logger.error("Failed to process %s: %s", file_path, result.error)
                        else:
                            logger.info(
                                "Processed %s: %d lines (%d parsed, %d unparsed)",
                                file_path, result.total_lines, result.parsed_lines, result.unparsed_lines,
                            )
                        partials.append(result)
                    except Exception:
                        logger.exception("Worker crashed while processing %s", file_path)

        result = self._merge(partials)
        result.processing_seconds = round(time.perf_counter() - start, 4)
        result.files_processed = [str(f) for f in files]
        logger.info(
            "Analysis complete: %d files, %d lines, %.4fs",
            len(files), result.total_lines, result.processing_seconds,
        )
        return result

    def _merge(self, partials: list[PartialStats]) -> AnalysisResult:
        """Combine per-file PartialStats into a single AnalysisResult."""
        level_counts: Counter = Counter()
        error_counts: Counter = Counter()
        rpm: Counter = Counter()
        total_lines = parsed_lines = unparsed_lines = 0
        exec_count = 0
        exec_sum = 0.0
        exec_sum_sq = 0.0
        exec_min = math.inf
        exec_max = -math.inf

        for p in partials:
            if p.error:
                continue
            total_lines += p.total_lines
            parsed_lines += p.parsed_lines
            unparsed_lines += p.unparsed_lines
            level_counts.update(p.level_counts)
            error_counts.update(p.error_message_counts)
            rpm.update(p.requests_per_minute)
            exec_count += p.exec_count
            exec_sum += p.exec_sum
            exec_sum_sq += p.exec_sum_sq
            if p.exec_count:
                exec_min = min(exec_min, p.exec_min)
                exec_max = max(exec_max, p.exec_max)

        exec_stats: dict = {"count": exec_count}
        if exec_count:
            mean = exec_sum / exec_count
            variance = max(exec_sum_sq / exec_count - mean * mean, 0.0)
            exec_stats.update(
                {
                    "mean_ms": round(mean, 3),
                    "stdev_ms": round(math.sqrt(variance), 3),
                    "min_ms": round(exec_min, 3),
                    "max_ms": round(exec_max, 3),
                }
            )
        else:
            exec_stats.update({"mean_ms": None, "stdev_ms": None, "min_ms": None, "max_ms": None})

        return AnalysisResult(
            total_lines=total_lines,
            parsed_lines=parsed_lines,
            unparsed_lines=unparsed_lines,
            level_counts=dict(level_counts),
            top_errors=error_counts.most_common(self.top_n_errors),
            requests_per_minute=dict(sorted(rpm.items())),
            execution_time_stats=exec_stats,
        )
