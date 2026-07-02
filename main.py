#!/usr/bin/env python3
"""CLI entry point for the Log File Analyzer.

Usage:
    python main.py --log-dir sample_logs --out-dir reports
    python main.py --log-dir /var/log/myapp --workers 8 --no-multiprocessing
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from log_analyzer import LogAnalyzer, CSVExporter, JSONExporter, ConsoleDashboard
from log_analyzer.exceptions import LogAnalyzerError
from log_analyzer.logger_config import configure_logging


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Scalable log file analyzer")
    parser.add_argument("--log-dir", required=True, help="Directory containing log files")
    parser.add_argument("--out-dir", default="reports", help="Directory to write reports to")
    parser.add_argument("--workers", type=int, default=None, help="Number of worker processes")
    parser.add_argument("--top-n", type=int, default=10, help="Number of top errors to report")
    parser.add_argument(
        "--no-multiprocessing",
        action="store_true",
        help="Use threads instead of processes (useful for debugging)",
    )
    parser.add_argument("--verbose", action="store_true", help="Enable debug logging")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_arg_parser().parse_args(argv)
    logger = configure_logging(
        level=logging.INFO, log_file="log_analyzer.log", verbose=args.verbose
    )

    try:
        analyzer = LogAnalyzer(
            log_dir=args.log_dir,
            max_workers=args.workers,
            use_multiprocessing=not args.no_multiprocessing,
            top_n_errors=args.top_n,
        )
        result = analyzer.analyze()

        out_dir = Path(args.out_dir)
        csv_path = CSVExporter().export(result, out_dir / "report.csv")
        json_path = JSONExporter().export(result, out_dir / "summary.json")

        ConsoleDashboard(result).display()
        print(f"\nCSV report:  {csv_path}")
        print(f"JSON summary: {json_path}")
        return 0

    except LogAnalyzerError as exc:
        logger.error("Analysis failed: %s", exc)
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except Exception:
        logger.exception("Unexpected error")
        print("An unexpected error occurred. See log_analyzer.log for details.", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
