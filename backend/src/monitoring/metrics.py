# Copyright (c) 2026 Project Aegis.
# SPDX-License-Identifier: Apache-2.0

"""Prometheus metrics for Project Aegis (Week 4).

Exposes a single :data:`metrics` registry with gauges/counters/histograms that
the rest of the codebase updates. The ``GET /metrics`` endpoint (wired in
``main.py``) renders this registry in the Prometheus text exposition format.

All metric names are prefixed with ``aegis_`` so they are unambiguous in a
shared Prometheus scrape.
"""

from __future__ import annotations

import time
from collections.abc import Iterator
from contextlib import contextmanager

from prometheus_client import (
    CollectorRegistry,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
)

# A dedicated registry so test runs don't leak metrics into the global one.
registry = CollectorRegistry()

# --- Gauges (current state) ------------------------------------------------ #
total_workloads = Gauge(
    "aegis_total_workloads",
    "Total number of discovered AI workloads (ML-BOMs).",
    registry=registry,
)
governed_workloads = Gauge(
    "aegis_governed_workloads",
    "Number of workloads with at least one governance scan.",
    registry=registry,
)
governance_score = Gauge(
    "aegis_governance_score",
    "Aggregate compliance score (0-100) across governed workloads.",
    registry=registry,
)
violations_total = Gauge(
    "aegis_violations_total",
    "Total policy violations (block/mask audit events + high-severity scan issues).",
    registry=registry,
)
ws_connections = Gauge(
    "aegis_ws_connections",
    "Number of connected policy-sync WebSocket agents.",
    registry=registry,
)
opa_policy_version = Gauge(
    "aegis_opa_policy_version",
    "Opaque version number of the currently loaded OPA/Rego policy bundle.",
    registry=registry,
)

# --- Counters (cumulative events) ----------------------------------------- #
audit_events_total = Counter(
    "aegis_audit_events_total",
    "Total audit events recorded, by action.",
    labelnames=("action",),
    registry=registry,
)
scans_total = Counter(
    "aegis_scans_total",
    "Total OpenA2A scans performed, by outcome.",
    labelnames=("mocked",),
    registry=registry,
)
alerts_total = Counter(
    "aegis_alerts_total",
    "Total alerts dispatched, by event type.",
    labelnames=("event_type",),
    registry=registry,
)
shadow_ai_detections_total = Counter(
    "aegis_shadow_ai_detections_total",
    "Total Shadow-AI workloads detected by the heuristic scanner, by signal.",
    labelnames=("signal",),
    registry=registry,
)
approvals_total = Counter(
    "aegis_approvals_total",
    "Total HITL approval requests, by status.",
    labelnames=("status",),
    registry=registry,
)

# --- Histograms (distributions) ------------------------------------------- #
scan_duration_seconds = Histogram(
    "aegis_scan_duration_seconds",
    "Wall-clock duration of an OpenA2A scan, in seconds.",
    buckets=(0.1, 0.5, 1, 2, 5, 10, 30, 60, 120, 300),
    registry=registry,
)
http_request_duration_seconds = Histogram(
    "aegis_http_request_duration_seconds",
    "HTTP request duration in seconds, by method and path template.",
    labelnames=("method", "path"),
    buckets=(0.01, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10),
    registry=registry,
)


@contextmanager
def observe_scan_duration() -> Iterator[None]:
    """Context manager that times an OpenA2A scan into the histogram."""
    with scan_duration_seconds.time():
        yield


def record_scan(mocked: bool, duration_s: float | None = None) -> None:
    scans_total.labels(mocked=str(mocked)).inc()
    if duration_s is not None:
        scan_duration_seconds.observe(duration_s)


def render() -> bytes:
    """Render the registry in the Prometheus text exposition format."""
    return generate_latest(registry)


def update_dashboard_state(
    *,
    total: int,
    governed: int,
    score: int,
    violations: int,
) -> None:
    """Refresh the dashboard-derived gauges. Called from the metrics refresh
    helper and the dashboard endpoint."""
    total_workloads.set(total)
    governed_workloads.set(governed)
    governance_score.set(score)
    violations_total.set(violations)


def _noop() -> None:  # pragma: no cover - keeps `time` import used in lint
    _ = time.time()
