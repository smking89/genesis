"""Non-blocking host and optional game-server health telemetry."""

from __future__ import annotations

import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

try:  # psutil is optional; Linux has a /proc fallback below.
    import psutil
except ImportError:  # pragma: no cover - exercised only on minimal hosts
    psutil = None

WARNING_CPU = 75.0
CRITICAL_CPU = 90.0
WARNING_RAM = 80.0
CRITICAL_RAM = 90.0
WARNING_FPS = 30.0
CRITICAL_FPS = 15.0


def _status(reasons: list[str], critical: bool) -> str:
    if critical:
        return "critical"
    return "warning" if reasons else "ok"


def evaluate_hardware(
    cpu_percent: float | None,
    ram_percent: float | None,
    fps: float | None = None,
) -> dict[str, Any]:
    """Evaluate the documented yellow/red thresholds without blocking."""
    reasons: list[str] = []
    critical_reasons: list[str] = []
    if cpu_percent is not None:
        if cpu_percent > CRITICAL_CPU:
            critical_reasons.append(f"CPU {cpu_percent:.1f}% above {CRITICAL_CPU:.0f}%")
        elif cpu_percent > WARNING_CPU:
            reasons.append(f"CPU {cpu_percent:.1f}% above {WARNING_CPU:.0f}%")
    if ram_percent is not None:
        if ram_percent > CRITICAL_RAM:
            critical_reasons.append(f"RAM {ram_percent:.1f}% above {CRITICAL_RAM:.0f}%")
        elif ram_percent > WARNING_RAM:
            reasons.append(f"RAM {ram_percent:.1f}% above {WARNING_RAM:.0f}%")
    if fps is not None:
        if fps < CRITICAL_FPS:
            critical_reasons.append(f"server FPS {fps:.1f} below {CRITICAL_FPS:.0f}")
        elif fps < WARNING_FPS:
            reasons.append(f"server FPS {fps:.1f} below {WARNING_FPS:.0f}")
    return {
        "status": _status(reasons + critical_reasons, bool(critical_reasons)),
        "reasons": critical_reasons + reasons,
    }


def _proc_cpu_percent(previous: tuple[int, int] | None) -> tuple[float, tuple[int, int] | None]:
    try:
        line = Path("/proc/stat").read_text(encoding="utf-8").splitlines()[0]
        values = [int(value) for value in line.split()[1:]]
        total = sum(values)
        idle = values[3] + (values[4] if len(values) > 4 else 0)
    except (OSError, ValueError, IndexError):
        return 0.0, previous
    if previous is None:
        return 0.0, (total, idle)
    total_delta = total - previous[0]
    idle_delta = idle - previous[1]
    if total_delta <= 0:
        return 0.0, (total, idle)
    return max(0.0, min(100.0, 100.0 * (total_delta - idle_delta) / total_delta)), (total, idle)


def _proc_memory() -> tuple[float | None, float | None, float | None]:
    try:
        values: dict[str, int] = {}
        for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
            name, value = line.split(":", 1)
            values[name] = int(value.strip().split()[0])
        total = values.get("MemTotal", 0)
        available = values.get("MemAvailable", 0)
    except (OSError, ValueError):
        return None, None, None
    if total <= 0:
        return None, None, None
    used = max(0, total - available)
    return (
        round(used / total * 100.0, 1),
        round(available / 1024**2, 2),
        round(total / 1024**2, 2),
    )


class HostMonitor:
    """Sample CPU/RAM without sleeping and merge optional server FPS/entities."""

    def __init__(self) -> None:
        self._previous_cpu: tuple[int, int] | None = None

    def sample(self, servers: list[dict[str, Any]] | None = None) -> dict[str, Any]:
        cpu: float | None
        if psutil is not None:
            cpu = float(psutil.cpu_percent(interval=None))
            memory = psutil.virtual_memory()
            ram = float(memory.percent)
            available = round(float(memory.available) / 1024**3, 2)
            total = round(float(memory.total) / 1024**3, 2)
        else:
            cpu, self._previous_cpu = _proc_cpu_percent(self._previous_cpu)
            ram, available, total = _proc_memory()

        fps_values = [
            float(server["fps"])
            for server in servers or []
            if server.get("fps") is not None
        ]
        entity_values = [
            int(server["entity_count"])
            for server in servers or []
            if server.get("entity_count") is not None
        ]
        fps = min(fps_values) if fps_values else None
        evaluation = evaluate_hardware(cpu, ram, fps)
        return {
            "sampled_at": datetime.now(UTC).isoformat(),
            "cpu_percent": round(cpu, 1) if cpu is not None else None,
            "ram_percent": round(ram, 1) if ram is not None else None,
            "available_gb": available,
            "total_gb": total,
            "fps": round(fps, 1) if fps is not None else None,
            "entity_count": sum(entity_values) if entity_values else None,
            "warning": evaluation["status"],
            "status": evaluation["status"],
            "reasons": evaluation["reasons"],
            "summary": (
                "Host healthy"
                if evaluation["status"] == "ok"
                else "; ".join(evaluation["reasons"])
            ),
        }


def sample_hardware(
    servers: list[dict[str, Any]] | None = None,
    *,
    monitor: HostMonitor | None = None,
) -> dict[str, Any]:
    return (monitor or HostMonitor()).sample(servers)


def sleep_seconds(seconds: float) -> None:
    """Small seam used by tests that want deterministic time."""
    time.sleep(seconds)
