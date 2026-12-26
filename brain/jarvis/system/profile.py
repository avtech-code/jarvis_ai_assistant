"""Detect OS, CPU, RAM, GPU name, and VRAM for model tier selection."""

from __future__ import annotations

import os
import platform
import shutil
import subprocess
from typing import Optional
from pydantic import BaseModel


class SystemProfile(BaseModel):
    """Detected hardware profile used to pick a model tier."""

    os: str
    cpu_cores: int
    total_ram_gb: float
    gpu_name: Optional[str] = None
    gpu_vram_gb: Optional[float] = None


def _read_total_ram_gb() -> float:
    """Return total RAM in GB, best effort. Never crashes."""
    try:
        if os.path.exists("/proc/meminfo"):
            with open("/proc/meminfo", "r", encoding="utf-8") as f:
                for line in f:
                    if line.startswith("MemTotal:"):
                        # MemTotal:        8157632 kB
                        parts = line.split()
                        if len(parts) >= 2:
                            kb = int(parts[1])
                            return round(kb / 1024 / 1024, 2)
    except (OSError, ValueError):
        pass
    return 0.0


def _detect_gpu() -> tuple[Optional[str], Optional[float]]:
    """Detect GPU name and VRAM via nvidia-smi. Never crashes."""
    nvidia_smi = shutil.which("nvidia-smi")
    if not nvidia_smi:
        return None, None
    try:
        result = subprocess.run(
            [
                nvidia_smi,
                "--query-gpu=name,memory.total",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            timeout=10,
        )
        if result.returncode != 0 or not result.stdout.strip():
            return None, None
        line = result.stdout.strip().splitlines()[0]
        parts = [p.strip() for p in line.split(",")]
        if len(parts) >= 2:
            name = parts[0] or None
            vram_mb = int(parts[1])
            return name, round(vram_mb / 1024, 2)
    except (subprocess.TimeoutExpired, OSError, ValueError, IndexError):
        pass
    return None, None


def get_profile() -> SystemProfile:
    """Return the detected system profile. Never crashes."""
    gpu_name, gpu_vram_gb = _detect_gpu()
    return SystemProfile(
        os=platform.system(),
        cpu_cores=os.cpu_count() or 1,
        total_ram_gb=_read_total_ram_gb(),
        gpu_name=gpu_name,
        gpu_vram_gb=gpu_vram_gb,
    )


def main() -> None:
    """Print the detected system profile as JSON."""
    import json

    profile = get_profile()
    print(json.dumps(profile.model_dump(), indent=2))


if __name__ == "__main__":
    main()
