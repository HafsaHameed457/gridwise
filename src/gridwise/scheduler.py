"""Minimal recurring scheduler process.

Runs the EIA pull on an interval. In deployment this runs as its own process or
container (see docker-compose); GitHub Actions cron is an alternative.
"""

import time
from collections.abc import Callable

from gridwise.config import get_settings
from gridwise.sources.pull_eia import main as pull_eia_main


def run_scheduled(
    task: Callable[[], None], *, interval_seconds: int, iterations: int | None = None
) -> int:
    """Run task repeatedly; iterations=None loops forever. Returns the run count."""
    runs = 0
    while iterations is None or runs < iterations:
        task()
        runs += 1
        if iterations is not None and runs >= iterations:
            break
        time.sleep(interval_seconds)
    return runs


def main() -> None:
    interval = get_settings().ingest_interval_hours * 3600
    print(f"Scheduler started; running the EIA pull every {interval // 3600}h")
    run_scheduled(pull_eia_main, interval_seconds=interval)


if __name__ == "__main__":
    main()
