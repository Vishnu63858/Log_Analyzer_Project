# Log File Analyzer

A scalable, multi-format log file analyzer written in pure-Python (standard
library only — no third-party dependencies required).

It reads a directory of log files (potentially in *different* formats
simultaneously), parses them in parallel, and produces error/warning/info
counts, top-10 error frequencies, requests-per-minute, and execution-time
statistics — exported as CSV and JSON, plus a console dashboard.

## Features

- **Multi-format parsing** via a strategy pattern (`CompositeLogParser`):
  - Standard application logs: `2026-06-30 08:00:00,000 - ERROR - module - message`
  - Apache/Nginx combined access logs: `IP - - [date] "METHOD path HTTP/1.1" status size resp_time`
  - Newline-delimited JSON logs: `{"timestamp": ..., "level": ..., "message": ...}`
  - New formats can be added by writing one class and registering it —
    no changes needed elsewhere.
- **Scalable by design**:
  - Each file is *streamed* line-by-line (never loaded fully into memory),
    so multi-gigabyte files are handled with constant memory per worker.
  - Files are processed in **parallel worker processes**
    (`concurrent.futures.ProcessPoolExecutor`) so parsing scales across
    CPU cores. A thread-based fallback (`--no-multiprocessing`) is also
    available for debugging or restricted environments.
  - Only small aggregated statistics (Counters, running sums) cross the
    process boundary — not individual parsed records — keeping IPC cost
    low regardless of file size.
  - Verified on a synthetic 1,000,000-line / ~64MB, 4-file dataset:
    processed end-to-end (parse + aggregate + export) in ~13.6s with 4
    worker processes.
- **Metrics produced**:
  - Error / Warning / Info (/ Critical / Unknown) counts
  - Top 10 most frequent error messages
  - Requests per minute (from access-log / request-style entries)
  - Execution time statistics: count, mean, standard deviation, min, max
    (computed with a streaming accumulator, so no need to hold every
    sample in memory)
- **Exports**: flat CSV report (`report.csv`) and structured JSON summary
  (`summary.json`)
- **Console dashboard**: bar-chart-style text summary
- **Engineering practices**: OOP (strategy pattern for parsers, single
  responsibility classes), custom exception hierarchy, structured logging
  (console + file), full type hints, and 30 unit tests.

## Project layout

```
log_analyzer_project/
├── log_analyzer/               # the package
│   ├── __init__.py             # public API
│   ├── models.py                # LogLevel, LogEntry, AnalysisResult
│   ├── parsers.py               # StandardAppLogParser, AccessLogParser, JsonLogParser, CompositeLogParser
│   ├── worker.py                # process_file() — per-file streaming aggregation (runs in worker processes)
│   ├── analyzer.py              # LogAnalyzer — discovery, parallel execution, merging
│   ├── exporter.py              # CSVExporter, JSONExporter
│   ├── dashboard.py             # ConsoleDashboard
│   ├── exceptions.py            # LogAnalyzerError hierarchy
│   └── logger_config.py         # configure_logging()
├── tests/
│   ├── test_parsers.py
│   ├── test_analyzer.py
│   └── test_exporter.py
├── sample_logs/                 # generated sample data (3 formats, 4 files)
├── reports/                      # generated report.csv + summary.json
├── generate_sample_logs.py      # regenerates sample_logs/
├── main.py                       # CLI entry point
├── unit_test_results.txt        # captured `unittest` run output
└── README.md
```

## Requirements

Python 3.10+, standard library only. No `pip install` needed.

## Usage

Generate sample data (already included, but regeneratable):

```bash
python3 generate_sample_logs.py
```

Run the analyzer:

```bash
python3 main.py --log-dir sample_logs --out-dir reports
```

Options:

```
--log-dir DIR            Directory containing log files (required)
--out-dir DIR             Directory to write report.csv / summary.json (default: reports)
--workers N                Number of worker processes (default: CPU count)
--top-n N                  Number of top errors to report (default: 10)
--no-multiprocessing      Use threads instead of processes (debugging)
--verbose                  Enable debug-level logging
```

This prints a console dashboard and writes `reports/report.csv` and
`reports/summary.json`.

### Using it as a library

```python
from log_analyzer import LogAnalyzer, CSVExporter, JSONExporter, ConsoleDashboard

analyzer = LogAnalyzer("sample_logs", max_workers=4)
result = analyzer.analyze()

CSVExporter().export(result, "reports/report.csv")
JSONExporter().export(result, "reports/summary.json")
ConsoleDashboard(result).display()
```

## Design notes

- **Parsing strategy**: `CompositeLogParser` tries each registered format
  parser in turn and returns the first match, so a directory containing a
  mix of application logs, access logs, and JSON logs is handled
  transparently in one pass.
- **Error resilience**: a malformed line never crashes the run — it's
  counted as `unparsed_lines` and logged at DEBUG/INFO level. A file-level
  failure (permissions, missing file, bad encoding) is captured per-file
  and logged as an error, without aborting the rest of the batch.
- **Execution-time extraction** intentionally only matches explicit
  duration phrasing (`took/completed in/executed in Nms`) rather than any
  bare `Nms` substring, so numbers embedded in unrelated messages (e.g. a
  timeout *threshold* like "after 30000ms") don't pollute the execution
  time statistics.
- **Streaming statistics**: execution-time mean/stdev are computed with a
  running sum / sum-of-squares accumulator (no per-sample storage), and
  requests-per-minute / top-errors use `collections.Counter`, both of
  which scale to arbitrarily large files with bounded memory overhead
  independent of file size (bounded by the number of *distinct* keys, not
  the number of lines).

## Running the tests

```bash
python3 -m unittest discover -s tests -v
```

All 30 unit tests pass (parsers, analyzer/worker aggregation and merging,
exporters, and dashboard rendering). Output captured in
`unit_test_results.txt`.

## Extending

To support a new log format, implement `LogLineParser`:

```python
class MyFormatParser(LogLineParser):
    name = "my_format"
    def parse(self, line, source_file, line_number):
        # return a LogEntry if this line matches your format, else None
        ...
```

and add it to the list passed into `CompositeLogParser(parsers=[...])`
(or append it to the default list in `CompositeLogParser.__init__`).
