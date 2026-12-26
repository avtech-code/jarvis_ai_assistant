"""Lightweight live system metrics (CPU, RAM, GPU) with zero extra dependencies."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Optional

_last_cpu_total: Optional[int] = None
_last_cpu_idle: Optional[int] = None


def read_cpu_percent() -> Optional[float]:
    """Return overall CPU utilization percentage on Linux via /proc/stat."""
    global _last_cpu_total, _last_cpu_idle
    stat_path = Path("/proc/stat")
    if not stat_path.exists():
        return None
    try:
        first = stat_path.read_text().splitlines()[0].split()
        values = [int(v) for v in first[1:]]
        idle = values[3] + (values[4] if len(values) > 4 else 0)
        total = sum(values)
    except (IndexError, ValueError, OSError):
        return None

    if _last_cpu_total is None or _last_cpu_idle is None:
        _last_cpu_total = total
        _last_cpu_idle = idle
        return 0.0

    delta_total = total - _last_cpu_total
    delta_idle = idle - _last_cpu_idle
    _last_cpu_total = total
    _last_cpu_idle = idle

    if delta_total <= 0:
        return 0.0
    used = max(0.0, min(100.0, (1.0 - delta_idle / delta_total) * 100.0))
    return round(used, 1)


def read_ram_percent() -> Optional[float]:
    """Return RAM utilization percentage on Linux via /proc/meminfo."""
    mem_path = Path("/proc/meminfo")
    if not mem_path.exists():
        return None
    try:
        info: dict[str, int] = {}
        for line in mem_path.read_text().splitlines():
            parts = line.split()
            if len(parts) >= 2:
                info[parts[0].rstrip(":")] = int(parts[1])
        total = info.get("MemTotal", 0)
        available = info.get("MemAvailable", info.get("MemFree", 0))
        if total <= 0:
            return None
        return round((1.0 - available / total) * 100.0, 1)
    except (ValueError, OSError):
        return None


def read_gpu_percent() -> Optional[float]:
    """Return NVIDIA GPU utilization percentage via nvidia-smi if available."""
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=utilization.gpu", "--format=csv,noheader,nounits"],
            stderr=subprocess.DEVNULL,
            timeout=1.5,
            text=True,
        ).strip()
        if not out:
            return None
        return round(float(out.splitlines()[0].strip()), 1)
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def collect_metrics() -> dict[str, Optional[float]]:
    """Collect current CPU, RAM, and optional GPU utilization percentages."""
    return {
        "cpu": read_cpu_percent(),
        "ram": read_ram_percent(),
        "gpu": read_gpu_percent(),
    }
