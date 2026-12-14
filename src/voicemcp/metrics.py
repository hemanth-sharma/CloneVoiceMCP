"""Minimal Prometheus-style metrics: counters, gauges, coarse histograms.

Deliberately hand-rolled - one small class beats a client library
dependency for an MVP, and the text format is stable enough for scraping.
"""

import threading
from collections import defaultdict

_BUCKETS = (0.05, 0.1, 0.25, 0.5, 1.0, 2.0, 5.0, 10.0, 30.0, 60.0, 300.0)


def _label_key(name: str, labels: dict[str, str]) -> str:
    if not labels:
        return name
    rendered = ",".join(f'{k}="{v}"' for k, v in sorted(labels.items()))
    return f"{name}{{{rendered}}}"


class Metrics:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._counters: dict[str, float] = defaultdict(float)
        self._gauges: dict[str, float] = {}
        self._histograms: dict[str, dict[str, float]] = defaultdict(
            lambda: {"count": 0.0, "sum": 0.0}
        )
        self._bucket_counts: dict[str, defaultdict[str, float]] = defaultdict(
            lambda: defaultdict(float)
        )

    def inc(self, name: str, amount: float = 1.0, **labels: str) -> None:
        with self._lock:
            self._counters[_label_key(name, labels)] += amount

    def gauge(self, name: str, value: float, **labels: str) -> None:
        with self._lock:
            self._gauges[_label_key(name, labels)] = value

    def observe(self, name: str, value: float, **labels: str) -> None:
        base = _label_key(name, labels)
        with self._lock:
            hist = self._histograms[base]
            hist["count"] += 1
            hist["sum"] += value
            for bound in _BUCKETS:
                if value <= bound:
                    self._bucket_counts[base][str(bound)] += 1

    def render(self) -> str:
        lines: list[str] = []
        with self._lock:
            for key, value in sorted(self._counters.items()):
                lines.append(f"{key} {value}")
            for key, value in sorted(self._gauges.items()):
                lines.append(f"{key} {value}")
            for base, hist in sorted(self._histograms.items()):
                lines.append(f"{base}_count {hist['count']}")
                lines.append(f"{base}_sum {hist['sum']}")
                cumulative = 0.0
                for bound in _BUCKETS:
                    cumulative += self._bucket_counts[base][str(bound)]
                    lines.append(f'{base}_bucket{{le="{bound}"}} {cumulative}')
                lines.append(f'{base}_bucket{{le="+Inf"}} {hist["count"]}')
        return "\n".join(lines) + "\n"
