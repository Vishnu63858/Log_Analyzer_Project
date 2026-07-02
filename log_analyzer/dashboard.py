"""A simple, dependency-free console dashboard for AnalysisResult."""

from __future__ import annotations

from .models import AnalysisResult

_BAR_WIDTH = 30


class ConsoleDashboard:
    """Renders an AnalysisResult as a readable text dashboard."""

    def __init__(self, result: AnalysisResult):
        self.result = result

    def render(self) -> str:
        lines: list[str] = []
        lines.append(self._header("LOG FILE ANALYZER - DASHBOARD"))
        lines.append(f" Files processed : {len(self.result.files_processed)}")
        lines.append(f" Total lines     : {self.result.total_lines}")
        lines.append(f" Parsed lines    : {self.result.parsed_lines}")
        lines.append(f" Unparsed lines  : {self.result.unparsed_lines}")
        lines.append(f" Processing time : {self.result.processing_seconds}s")
        lines.append("")

        lines.append(self._header("LEVEL COUNTS"))
        max_count = max(self.result.level_counts.values(), default=1)
        for level, count in sorted(self.result.level_counts.items(), key=lambda kv: -kv[1]):
            bar = self._bar(count, max_count)
            lines.append(f" {level:<10} {count:>7}  {bar}")
        lines.append("")

        lines.append(self._header(f"TOP {len(self.result.top_errors)} ERRORS"))
        if not self.result.top_errors:
            lines.append(" (no errors found)")
        for rank, (message, count) in enumerate(self.result.top_errors, start=1):
            short_msg = (message[:70] + "...") if len(message) > 70 else message
            lines.append(f" {rank:>2}. [{count:>5}x] {short_msg}")
        lines.append("")

        lines.append(self._header("REQUESTS PER MINUTE (last 10 buckets)"))
        rpm_items = list(self.result.requests_per_minute.items())[-10:]
        if not rpm_items:
            lines.append(" (no request-style log entries found)")
        else:
            max_rpm = max(v for _, v in rpm_items) or 1
            for minute, count in rpm_items:
                bar = self._bar(count, max_rpm)
                lines.append(f" {minute}  {count:>5}  {bar}")
        lines.append("")

        lines.append(self._header("EXECUTION TIME STATISTICS (ms)"))
        stats = self.result.execution_time_stats
        if stats.get("count"):
            lines.append(f" samples : {stats['count']}")
            lines.append(f" mean    : {stats['mean_ms']}")
            lines.append(f" stdev   : {stats['stdev_ms']}")
            lines.append(f" min     : {stats['min_ms']}")
            lines.append(f" max     : {stats['max_ms']}")
        else:
            lines.append(" (no timing data found)")
        lines.append("=" * 60)

        return "\n".join(lines)

    def display(self) -> None:
        print(self.render())

    @staticmethod
    def _header(title: str) -> str:
        return f"\n{'=' * 60}\n {title}\n{'-' * 60}"

    @staticmethod
    def _bar(value: int, max_value: int) -> str:
        filled = int((value / max_value) * _BAR_WIDTH) if max_value else 0
        return "#" * filled
