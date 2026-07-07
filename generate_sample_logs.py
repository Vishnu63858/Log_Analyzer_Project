#!/usr/bin/env python3
"""Generates sample log files (3 formats) into sample_logs/ for demo/testing."""

from __future__ import annotations

import json
import random
from datetime import datetime, timedelta
from pathlib import Path

random.seed(42)

OUT_DIR = Path("sample_logs")

ERROR_MESSAGES = [
    "Database connection timeout after 30000ms",
    "Failed to authenticate user: invalid token",
    "NullPointerException in OrderService.process()",
    "Payment gateway returned status 503",
    "Unable to write to disk: no space left on device",
]
WARNING_MESSAGES = [
    "Cache miss ratio exceeds threshold (85%)",
    "Deprecated API endpoint called: /v1/legacy",
    "Retry attempt 2/3 for external service call",
    "Slow query detected: 1450ms",
]
INFO_MESSAGES = [
    "User login successful",
    "Order #{n} created successfully",
    "Scheduled job 'cleanup' completed in {ms}ms",
    "Cache warmed for region 'us-east-1'",
]
MODULES = ["auth.service", "order.service", "db.pool", "payment.gateway", "cache.manager"]

PATHS = ["/api/users", "/api/orders", "/api/payments", "/api/health", "/api/products/42"]
METHODS = ["GET", "POST", "PUT", "DELETE"]
STATUSES = [200, 200, 200, 201, 301, 400, 404, 500, 503]


def gen_standard_app_log(path: Path, start: datetime, n: int) -> None:
    with path.open("w") as f:
        t = start
        for i in range(n):
            t += timedelta(milliseconds=random.randint(50, 4000))
            roll = random.random()
            if roll < 0.08:
                level, msg = "ERROR", random.choice(ERROR_MESSAGES)
            elif roll < 0.20:
                level, msg = "WARNING", random.choice(WARNING_MESSAGES)
            else:
                level = "INFO"
                template = random.choice(INFO_MESSAGES)
                msg = template.format(n=random.randint(1000, 9999), ms=random.randint(5, 500))
            module = random.choice(MODULES)
            ts = t.strftime("%Y-%m-%d %H:%M:%S,%f")[:-3]
            f.write(f"{ts} - {level} - {module} - {msg}\n")
            # occasional malformed line to exercise unparsed-line handling
            if random.random() < 0.01:
                f.write("!!! CORRUPTED LOG LINE - IGNORE !!!\n")


def gen_access_log(path: Path, start: datetime, n: int) -> None:
    with path.open("w") as f:
        t = start
        for i in range(n):
            t += timedelta(milliseconds=random.randint(20, 2500))
            ip = f"10.0.{random.randint(0,255)}.{random.randint(0,255)}"
            method = random.choice(METHODS)
            path_ = random.choice(PATHS)
            status = random.choice(STATUSES)
            size = random.randint(200, 50000)
            resp_time = round(random.uniform(0.005, 1.2), 3)
            ts = t.strftime("%d/%b/%Y:%H:%M:%S +0000")
            f.write(f'{ip} - - [{ts}] "{method} {path_} HTTP/1.1" {status} {size} {resp_time}\n')


def gen_json_log(path: Path, start: datetime, n: int) -> None:
    with path.open("w") as f:
        t = start
        for i in range(n):
            t += timedelta(milliseconds=random.randint(30, 3000))
            roll = random.random()
            if roll < 0.10:
                level, msg = "ERROR", random.choice(ERROR_MESSAGES)
            elif roll < 0.22:
                level, msg = "WARNING", random.choice(WARNING_MESSAGES)
            else:
                level, msg = "INFO", random.choice(INFO_MESSAGES).format(
                    n=random.randint(1000, 9999), ms=random.randint(5, 500)
                )
            record = {
                "timestamp": t.strftime("%Y-%m-%dT%H:%M:%S"),
                "level": level,
                "message": msg,
                "duration_ms": round(random.uniform(1, 800), 2),
                "path": random.choice(PATHS) if random.random() < 0.5 else None,
            }
            f.write(json.dumps(record) + "\n")


def main() -> None:
    OUT_DIR.mkdir(exist_ok=True)
    base = datetime(2026, 6, 30, 8, 0, 0)

    gen_standard_app_log(OUT_DIR / "application.log", base, 2600)
    gen_access_log(OUT_DIR / "access.log", base, 4200)
    gen_json_log(OUT_DIR / "service_events.jsonl", base, 1800)
    gen_standard_app_log(OUT_DIR / "worker.log", base + timedelta(hours=1), 1200)
    gen_standard_app_log(OUT_DIR / "auth.log", base + timedelta(hours=2), 1400)
    gen_standard_app_log(OUT_DIR / "cache.log", base + timedelta(hours=3), 1000)

    total = sum(1 for f in OUT_DIR.glob("*") for _ in open(f, encoding="utf-8"))
    print(f"Generated {total} total lines across {len(list(OUT_DIR.glob('*')))} files in {OUT_DIR}/")


if __name__ == "__main__":
    main()
