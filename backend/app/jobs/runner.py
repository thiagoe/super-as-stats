"""Minimal in-process job runner using threading.Timer for periodic jobs."""
from __future__ import annotations

import logging
import threading
from datetime import UTC, datetime
from typing import Callable

LOGGER = logging.getLogger("as_stats.jobs")


class PeriodicJob:
    def __init__(self, name: str, interval_seconds: int, fn: Callable[[], None]) -> None:
        self.name = name
        self.interval_seconds = interval_seconds
        self.fn = fn
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._thread = threading.Thread(target=self._loop, daemon=True, name=f"job-{self.name}")
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        try:
            self.fn()
        except Exception:
            LOGGER.exception("job %s failed on first run", self.name)
        while not self._stop.wait(self.interval_seconds):
            try:
                self.fn()
            except Exception:
                LOGGER.exception("job %s failed", self.name)


_jobs: list[PeriodicJob] = []


def register(name: str, interval_seconds: int, fn: Callable[[], None]) -> None:
    _jobs.append(PeriodicJob(name, interval_seconds, fn))


def start_all() -> None:
    for job in _jobs:
        LOGGER.info("starting job %s interval=%ss", job.name, job.interval_seconds)
        job.start()


def stop_all() -> None:
    for job in _jobs:
        job.stop()
