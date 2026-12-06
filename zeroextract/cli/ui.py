"""Interactive terminal UI and progress visualization for ZeroExtract."""

from __future__ import annotations

import io
import math
import os
import shutil
import sys
import time
from typing import TextIO


class TerminalUI:
    """Terminal progress display and status renderer."""

    def __init__(
        self,
        stream: TextIO | None = None,
        quiet: bool = False,
        verbose: bool = False,
        *,
        error_stream: TextIO | None = None,
    ) -> None:
        self.stream = stream if stream is not None else sys.stdout
        self.error_stream = error_stream if error_stream is not None else sys.stderr
        self.quiet = quiet
        self.verbose = verbose
        self._last_render_time = 0.0
        self._progress_sample: tuple[float, int] | None = None
        self._sampled_speed = 0.0
        self._is_tty = hasattr(self.stream, "isatty") and self.stream.isatty()

        # Check for unicode block character support
        encoding = getattr(self.stream, "encoding", "utf-8") or "utf-8"
        try:
            "█".encode(encoding)
            self._fill_char = "█"
            self._empty_char = "░"
        except (UnicodeEncodeError, LookupError):
            self._fill_char = "="
            self._empty_char = "-"

    def format_throughput(self, bytes_per_sec: float) -> str:
        """Formats byte transfer rate as a human-readable throughput string."""
        if math.isinf(bytes_per_sec) or math.isnan(bytes_per_sec) or bytes_per_sec <= 0:
            return "0.00 B/s"

        units = ["B/s", "KB/s", "MB/s", "GB/s", "TB/s"]
        rate = float(bytes_per_sec)
        idx = 0
        while rate >= 1024.0 and idx < len(units) - 1:
            rate /= 1024.0
            idx += 1

        return f"{rate:.2f} {units[idx]}"

    def format_eta(self, seconds_remaining: float) -> str:
        """Formats remaining time as MM:SS or --:-- on unknown."""
        if math.isinf(seconds_remaining) or math.isnan(seconds_remaining) or seconds_remaining < 0:
            return "--:--"

        secs = int(seconds_remaining)
        if secs >= 3600:
            hours = secs // 3600
            mins = (secs % 3600) // 60
            s = secs % 60
            return f"{hours:02d}:{mins:02d}:{s:02d}"

        mins = secs // 60
        s = secs % 60
        return f"{mins:02d}:{s:02d}"

    def progress_metrics(
        self, current_bytes: int, total_bytes: int, speed: float = 0.0, eta: float = 0.0,
    ) -> tuple[str, str]:
        """Estimate missing rates from changes in reported bytes."""
        now = time.monotonic()
        sample = self._progress_sample
        if sample is None or current_bytes < sample[1]:
            self._progress_sample = (now, current_bytes)
            self._sampled_speed = 0.0
        elif now - sample[0] >= 0.25 and current_bytes > sample[1]:
            rate = (current_bytes - sample[1]) / (now - sample[0])
            self._sampled_speed = (self._sampled_speed + rate) / 2 if self._sampled_speed else rate
            self._progress_sample = (now, current_bytes)

        rate = speed if math.isfinite(speed) and speed > 0 else self._sampled_speed
        remaining = max(0, total_bytes - current_bytes)
        if remaining == 0:
            eta = 0.0
        elif not math.isfinite(eta) or eta <= 0:
            eta = math.ceil(remaining / rate) if rate > 0 else -1

        return self.format_throughput(rate) if rate > 0 else "—", self.format_eta(eta)

    def render_error(self, msg: str) -> None:
        """Renders an error message to the error stream."""
        err_msg = f"[ERROR] {msg}\n"
        try:
            if self.error_stream is not None:
                self.error_stream.write(err_msg)
                self.error_stream.flush()
        except Exception:
            pass

    def render_info(self, msg: str) -> None:
        """Renders an informational message."""
        if self.quiet:
            return
        try:
            self.stream.write(f"[INFO] {msg}\n")
            self.stream.flush()
        except Exception:
            pass

    def render_progress(
        self,
        current_bytes: int,
        total_bytes: int,
        current_member: str = "",
        speed: float = 0.0,
        eta: float = 0.0,
        force: bool = False,
    ) -> None:
        """Renders the extraction progress bar and stats."""
        if self.quiet or self.stream is None:
            return

        now = time.monotonic()
        if not force and current_bytes < total_bytes and (now - self._last_render_time < 0.1):
            return
        self._last_render_time = now

        ratio = (current_bytes / total_bytes) if total_bytes > 0 else 1.0
        ratio = max(0.0, min(1.0, ratio))
        pct = ratio * 100.0

        speed_str, eta_str = self.progress_metrics(current_bytes, total_bytes, speed, eta)

        cols = 80
        try:
            cols = shutil.get_terminal_size((80, 20)).columns
        except Exception:
            pass
        cols = max(30, cols)

        prefix = f"{pct:5.1f}% |"
        suffix = f"| {speed_str} ETA {eta_str}"

        # If terminal is very narrow or redirected non-tty
        if not self._is_tty:
            if force or (now - getattr(self, "_last_batch_time", 0.0) >= 1.0):
                self._last_batch_time = now
                self.stream.write(f"Progress: {pct:5.1f}% ({current_bytes}/{total_bytes} bytes) - {speed_str}\n")
                self.stream.flush()
            return

        bar_len = cols - len(prefix) - len(suffix) - 2
        bar_len = max(5, min(40, bar_len))

        fill_len = int(round(bar_len * ratio))
        empty_len = bar_len - fill_len
        bar_str = (self._fill_char * fill_len) + (self._empty_char * empty_len)

        line = f"\r{prefix}{bar_str}{suffix}"
        if len(line) > cols:
            line = line[:cols]

        self.stream.write(line)
        if current_bytes >= total_bytes:
            self.stream.write("\n")
        self.stream.flush()


__all__ = ["TerminalUI"]
