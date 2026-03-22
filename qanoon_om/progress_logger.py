#!/usr/bin/env python3
"""Progress logger with ETA calculation based on rolling average."""

from collections import deque
from datetime import timedelta
from typing import Deque


class ProgressLogger:
    """Tracks download times and calculates ETA."""

    def __init__(self, window_size: int = 3):
        self.window_size = window_size
        self._times: Deque[float] = deque(maxlen=window_size)
        self._start_time: float | None = None
        self._total = 0
        self._completed = 0

    def start(self, total: int) -> None:
        """Initialize progress tracking."""
        self._total = total
        self._completed = 0
        self._times.clear()
        self._start_time = None

    def update(self, download_time: float) -> None:
        """Record a completed download time."""
        self._times.append(download_time)
        if self._start_time is None:
            self._start_time = download_time

    @property
    def avg_time(self) -> float:
        """Get rolling average of last N download times."""
        if not self._times:
            return 0.0
        return sum(self._times) / len(self._times)

    def calculate_eta(self, remaining: int) -> timedelta:
        """Calculate estimated time remaining."""
        if remaining <= 0 or self.avg_time <= 0:
            return timedelta(0)
        return timedelta(seconds=int(remaining * self.avg_time))

    @staticmethod
    def format_eta(td: timedelta) -> str:
        """Format timedelta to human readable string."""
        total_seconds = int(td.total_seconds())
        if total_seconds <= 0:
            return "0s"

        hours, remainder = divmod(total_seconds, 3600)
        minutes, seconds = divmod(remainder, 60)

        parts = []
        if hours > 0:
            parts.append(f"{hours}h")
        if minutes > 0:
            parts.append(f"{minutes}m")
        if seconds > 0 or not parts:
            parts.append(f"{seconds}s")

        return " ".join(parts)

    def log_progress(self) -> str:
        """Log current progress and return status string."""
        self._completed += 1
        pct = (self._completed / self._total * 100) if self._total > 0 else 0
        eta = self.calculate_eta(self._total - self._completed)
        eta_str = self.format_eta(eta)

        status = (
            f"Progress: {self._completed}/{self._total} ({pct:.1f}%) | ETA: {eta_str}"
        )
        return status
